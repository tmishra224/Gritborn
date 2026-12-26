"""One organism's life in its own physics world.

`Trial.step()` advances exactly one fixed timestep. The headless evaluator and the renderer
drive the same object, so drawing cannot influence a result.
"""
from __future__ import annotations

import math
import weakref
from dataclasses import asdict, dataclass
from typing import Any

import pymunk
# Called directly in the inner loop: pymunk's wrappers cost several times the physics itself.
from pymunk._chipmunk_cffi import lib

from ..challenges.base import Challenge, Scenario
from ..core.config import ExperimentConfig
from ..genetics.genome import Genome, JointGene
from ..morphology.development import Phenotype, develop
from .senses import Sense


@dataclass
class TrialResult:
    valid: bool
    reason: str                      # why the trial ended
    success: bool
    progress: float
    displacement: float
    energy_used: float               # J drawn from the budget
    motor_work: float                # J of positive mechanical work
    time: float
    mass: float
    components: int
    motors: int
    max_speed: float
    energy_excess: float             # worst unexplained mechanical energy gain, J

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

# The four calls made in every step of every trial.
_step, _angle, _relax, _sin = lib.cpSpaceStep, lib.cpBodyGetAngle, lib.cpDampedRotarySpringSetRestAngle, math.sin

# Largest muscle stiffness, in units of inertia / timestep^2. Twice this let machines get 35% further than
# they do at fine steps, and evolution found those that profit most. At this value the bias is gone.
STIFFEST = 0.25
ROCK = 3.0                       # m, thickness of a roof, so that nothing gets through or over it


@dataclass
class _Motor:
    constraint: pymunk.SimpleMotor
    a: pymunk.Body
    b: pymunk.Body
    peak: float
    omega: float
    phase: float
    max_speed: float
    torque: float = 0.0              # signed torque actually delivered in the last step
    # Used only by motors with reflexes:
    limit: float = 0.0               # N m, the motor's own maximum
    amplitude: float = 0.0
    pushes: list[Sense] | None = None    # add to the torque command
    paces: list[Sense] | None = None     # change the speed of the rhythm
    push: float = 0.0
    pace: float = 1.0                # multiplies the frequency, 0 to 2
    shift: float = 0.0               # rad, phase gained or lost through pace so far


@dataclass
class _Muscle(_Motor):
    """A motor that pulls its joint toward an angle through a spring, as a muscle does its tendon.

    The motor turns the spring's far end. All the work it does goes into the spring, so it is known
    exactly, and a stretched spring can give back more power than the motor has.
    """
    rest: float = 0.0                # rad, joint angle when relaxed
    down: float = 0.0                # rad, furthest it may aim below and above that
    up: float = 0.0
    stiffness: float = 0.0           # N m/rad
    aim: float = 0.0                 # rad, angle at which the spring is slack now


def _take_apart(space: pymunk.Space) -> None:
    """Empty a world when its trial is gone, in one go and while everything in it still exists.

    Otherwise pymunk does it piece by piece, whenever Python happens to collect the pieces. With evolution running
    in a second thread, one thread then removed a joint while the other was going through the same world, and
    Chipmunk ended the whole program. This must stay a `weakref.finalize`, which keeps the world whole until it has
    run: when a trial and its sensors are collected as a cycle, a `__del__` comes after parts are already freed.
    """
    space.remove(*space.constraints, *space.shapes, *space.bodies)
    if space._static_body is not None:                   # the ground's body, which pymunk leaves out of `bodies`
        lib.cpSpaceRemoveBody(space._space, space._static_body._body)


class Trial:
    def __init__(self, genome: Genome, cfg: ExperimentConfig, challenge: Challenge,
                 scenario: Scenario, timestep: float | None = None) -> None:
        self.cfg, self.challenge, self.scenario = cfg, challenge, scenario
        self.dt = (timestep or cfg.physics.timestep) / scenario.finer
        self.phenotype: Phenotype = develop(genome, cfg.body.load)
        self.space = pymunk.Space()
        weakref.finalize(self, _take_apart, self.space).atexit = False
        self.space.gravity = (0, -scenario.gravity)
        self.space.iterations = cfg.physics.solver_iterations
        self._build_ground()
        self._build_organism()
        self._wire_reflexes()

        self.mass = sum(b.mass for b in self.bodies)
        self._masses = [(b._body, p.mass, p.inertia) for b, p in zip(self.bodies, self.phenotype.parts)]
        self.steps = 0
        self.settle_steps = round(cfg.physics.settle_time / self.dt)
        self.max_steps = round(challenge.duration / self.dt)
        self._last_step = self.settle_steps + self.max_steps
        # Checks run at a fixed simulated interval whatever the timestep.
        self._space = self.space._space
        self._idle_energy = (cfg.energy.idle_power + len(self.senses) * cfg.energy.sensor_power) * self.dt
        self._sense_every = max(1, round(1 / (cfg.physics.sense_rate * self.dt)))
        self._next_sense = self.settle_steps
        # Handles for the inner loop: (motor, constraint, body a, body b).
        drives = [(m, m.constraint._constraint, m.a._body, m.b._body) for m in self.motors]
        self._drives = [d for d in drives if not isinstance(d[0], _Muscle)]
        self._muscles = [d for d in drives if isinstance(d[0], _Muscle)]
        # The same with everything that stays as it is, worked out once.
        self._flexing = [(m, constraint, a, b, m.amplitude, m.omega, m.phase, m.rest, m.up, m.down,
                          m.max_speed * self.dt, m.limit / m.stiffness, m.stiffness, 0.5 * m.stiffness, m.pushes is None)
                         for m, constraint, a, b in self._muscles]
        self._corners = [(b._body, [(u * p.gene.length / 2, v * p.gene.width / 2)
                                    for u, v in ((1, 1), (1, -1), (-1, 1), (-1, -1))])
                         for b, p in zip(self.bodies, self.phenotype.parts)]
        # No corner above this height can be too deep, wherever it is.
        self._clear_height = scenario.terrain.top - cfg.physics.max_penetration
        self._roof_depth = scenario.terrain.lowest_roof + cfg.physics.max_penetration
        self.check_every = max(1, round(cfg.physics.check_interval * cfg.physics.timestep / self.dt))
        self.energy_left = cfg.energy.budget
        self.motor_work = 0.0        # positive work only
        self._net_work = 0.0         # signed, for the energy audit
        self.max_speed = 0.0
        self.energy_excess = 0.0
        self.settling = self.settle_steps > 0
        self.start_x = self.com()[0]
        self._furthest, self._furthest_at = 0.0, 0.0     # m and s, for the challenge's patience
        self._leap = 0.0             # m, greatest height so far, for challenges about jumping
        self.sway = 0.0, 0.0         # m/s2, how an earthquake pushes everything at the moment, sideways and up
        self._swayed_at = 0.0, 0.0   # centre of mass when that last changed
        self._energy_floor = self.mechanical_energy()
        self.done, self.valid, self.success, self.reason = False, True, False, ""

    # -- construction -----------------------------------------------------------------

    def _build_ground(self) -> None:
        t = self.scenario.terrain
        for s in t.sections:
            block = pymunk.Poly(self.space.static_body,
                                [(s.x0, s.y0), (s.x1, s.y1), (s.x1, t.floor), (s.x0, t.floor)])
            # Chipmunk multiplies the two coefficients; bodies use 1.
            block.friction = self.scenario.friction
            self.space.add(block)
        for s in t.roof:
            rock = pymunk.Poly(self.space.static_body,
                               [(s.x0, s.y0), (s.x1, s.y1), (s.x1, s.y1 + ROCK), (s.x0, s.y0 + ROCK)])
            rock.friction = self.scenario.friction
            self.space.add(rock)

    def _build_organism(self) -> None:
        self.bodies: list[pymunk.Body] = []
        for p in self.phenotype.parts:
            body = pymunk.Body(p.mass, p.inertia)
            x0 = self.scenario.offset
            body.position = p.x + x0, p.y + self.scenario.terrain.height(x0)
            body.angle = p.angle
            shape = pymunk.Poly.create_box(body, (p.gene.length, p.gene.width))
            shape.friction = 1.0
            # Links lie in parallel planes, as in a planar linkage: no self-collision.
            shape.filter = pymunk.ShapeFilter(group=1)
            self.space.add(body, shape)
            self.bodies.append(body)
            if len(self.bodies) == 1:
                self._first = shape
        self.motors: list[_Motor] = []
        self._pivots, self._springs = [], []
        driven = {w.motor for w in self.phenotype.wires}
        self._motor_of: dict[int, _Motor] = {}
        for i, link in enumerate(self.phenotype.links):
            g, a, b = link.gene, self.bodies[link.parent], self.bodies[link.child]
            pivot = pymunk.PivotJoint(a, b, link.parent_local, link.child_local)
            limit = pymunk.RotaryLimitJoint(a, b, g.angle + g.lower, g.angle + g.upper)
            # Chipmunk measures the spring angle as a - b.
            spring = pymunk.DampedRotarySpring(a, b, -g.angle, g.stiffness,
                                               self.cfg.physics.joint_damping)
            self.space.add(pivot, limit, spring)
            self._pivots.append((a._body, b._body, link.parent_local, link.child_local))
            if g.stiffness > 0:
                self._springs.append((a._body, b._body, g.angle, g.stiffness))
            muscles = self.cfg.body.muscles     # a muscle that never swings still holds its joint
            if g.motor and g.max_speed > 0 and g.max_torque > 0 and (g.amplitude > 0 or i in driven or muscles):
                if muscles:
                    self._motor_of[i] = self._build_muscle(g, a, b)
                    self.motors.append(self._motor_of[i])
                    continue
                motor = pymunk.SimpleMotor(a, b, 0.0)
                motor.max_force = 0.0
                self.space.add(motor)
                self.motors.append(_Motor(motor, a, b, g.max_torque * g.amplitude,
                                          2 * math.pi * g.frequency, g.phase, g.max_speed,
                                          limit=g.max_torque, amplitude=g.amplitude))
                self._motor_of[i] = self.motors[-1]

    def _build_muscle(self, g: JointGene, a: pymunk.Body, b: pymunk.Body) -> _Muscle:
        p = self.cfg.physics
        # A spring too stiff for the parts it moves cannot be simulated, so small parts get soft muscles.
        light = 1 / (1 / a.moment + 1 / b.moment)
        stiffness = min(g.max_torque / p.muscle_give, STIFFEST * light / p.timestep ** 2)
        # Chipmunk measures the spring angle as a - b.
        spring = pymunk.DampedRotarySpring(a, b, -g.angle, stiffness, p.muscle_damping * stiffness)
        self.space.add(spring)
        return _Muscle(spring, a, b, 0.0, 2 * math.pi * g.frequency, g.phase, g.max_speed,
                       limit=g.max_torque, amplitude=g.amplitude, rest=g.angle, down=-g.lower, up=g.upper,
                       stiffness=stiffness, aim=g.angle)

    def _wire_reflexes(self) -> None:
        self.senses: list[Sense] = []
        self._reactive: list[_Motor] = []
        for w in self.phenotype.wires:
            motor = self._motor_of.get(w.motor)
            if motor is None:                   # a motor too weak to exist
                continue
            if motor.pushes is None:
                motor.pushes, motor.paces = [], []
                self._reactive.append(motor)
            sense = Sense(w.gene, self, w.site)
            (motor.pushes if w.gene.drive == "torque" else motor.paces).append(sense)
            self.senses.append(sense)

    def _sense(self) -> None:
        """Read every sensor and update what the motors do until the next reading."""
        for m in self._reactive:
            m.push = sum(s.signal() for s in m.pushes)
            m.pace = min(2.0, max(0.0, 1.0 + sum(s.signal() for s in m.paces)))

    # -- measurements -----------------------------------------------------------------

    @property
    def time(self) -> float:
        """Seconds of powered life."""
        return max(0, self.steps - self.settle_steps) * self.dt

    @property
    def energy_used(self) -> float:
        return self.cfg.energy.budget - self.energy_left

    def com(self) -> tuple[float, float]:
        x = y = 0.0
        for body, mass, _ in self._masses:
            p = lib.cpBodyGetPosition(body)
            x += mass * p.x
            y += mass * p.y
        return x / self.mass, y / self.mass

    def displacement(self) -> float:
        """Metres achieved so far: the distance travelled or, if the challenge is about height, jumped."""
        return self._leap if self.challenge.vertical else self.com()[0] - self.start_x

    def _upswing(self) -> float:
        """Metres the centre of mass must still rise, whatever happens next: only gravity can slow it.

        Added to the clearance this is the height of a jump from the moment of take-off. A weak push that
        does not leave the ground counts a little too, so evolution has something to begin with.
        """
        up = sum(p.mass * lib.cpBodyGetVelocity(b._body).y
                 for b, p in zip(self.bodies, self.phenotype.parts)) / self.mass
        return max(0.0, up) ** 2 / (2 * self.scenario.gravity) if self.scenario.gravity else 0.0

    def clearance(self) -> float:
        """Distance from the machine's lowest corner to the ground below it. A chasm counts from its edge."""
        lowest = math.inf
        for body, part in zip(self.bodies, self.phenotype.parts):
            position, angle = lib.cpBodyGetPosition(body._body), lib.cpBodyGetAngle(body._body)
            a, b = part.gene.length / 2, part.gene.width / 2
            c, s = math.cos(angle), math.sin(angle)
            for u, w in ((a, b), (a, -b), (-a, b), (-a, -b)):
                ground = self.scenario.terrain.height(position.x + c * u - s * w)
                lowest = min(lowest, position.y + s * u + c * w - max(0.0, ground))
        return max(0.0, lowest)

    def mechanical_energy(self) -> float:
        """Kinetic + gravitational + elastic energy, J."""
        e, gravity = 0.0, self.scenario.gravity
        for body, mass, inertia in self._masses:
            v, w = lib.cpBodyGetVelocity(body), lib.cpBodyGetAngularVelocity(body)
            vx, vy = v.x, v.y
            e += 0.5 * mass * (vx * vx + vy * vy) + 0.5 * inertia * w ** 2
            e += mass * gravity * lib.cpBodyGetPosition(body).y
        for a, b, rest, k in self._springs:
            e += 0.5 * k * (_angle(b) - _angle(a) - rest) ** 2
        for m, _, a, b in self._muscles:
            e += 0.5 * m.stiffness * (_angle(b) - _angle(a) - m.aim) ** 2
        return e

    # -- dynamics ---------------------------------------------------------------------

    def step(self) -> None:
        """Advance one timestep of `dt` seconds."""
        if self.done:
            return
        steps = self.steps
        if self.settling and steps >= self.settle_steps:
            self.settling = False
            self.start_x = self.com()[0]
        dt, settling = self.dt, self.settling
        powered = not settling and self.energy_left > 0
        t = (steps - self.settle_steps) * dt if steps > self.settle_steps else 0.0
        before = []
        if powered and self._reactive and steps >= self._next_sense:
            self._next_sense = steps + self._sense_every
            self._sense()
        for m, constraint, a, b in self._drives:
            if not powered:
                command = 0.0
            elif m.pushes is None:
                command = m.peak * math.sin(m.omega * t + m.phase)
            else:
                m.shift += m.omega * (m.pace - 1.0) * dt
                drive = m.amplitude * math.sin(m.omega * t + m.phase + m.shift) + m.push
                command = m.limit * min(1.0, max(-1.0, drive))
            # The solver drives toward the speed limit with at most |command| of torque, which
            # bounds torque and speed together and stays stable for very light links.
            lib.cpConstraintSetMaxForce(constraint, abs(command))
            lib.cpSimpleMotorSetRate(constraint, -math.copysign(m.max_speed, command))
            m.torque = command
            before.append(lib.cpBodyGetAngularVelocity(b) - lib.cpBodyGetAngularVelocity(a))
        effort = self._flex(t, settling, powered) if self._flexing else 0.0
        _step(self._space, dt)
        self.steps = steps = steps + 1

        if not settling:
            drawn = self._idle_energy + effort
            for (m, constraint, a, b), w0 in zip(self._drives, before) if before else ():
                w1 = lib.cpBodyGetAngularVelocity(b) - lib.cpBodyGetAngularVelocity(a)
                direction = math.copysign(1.0, m.torque)
                # Chipmunk reports only the size of the impulse. Clearly past the speed limit it
                # must be braking; within 5% (solver residual) assume it drives, so that energy
                # is never undercharged.
                if w1 * direction > 1.05 * m.max_speed:
                    direction = -direction
                m.torque = direction * lib.cpConstraintGetImpulse(constraint) / dt
                work = m.torque * 0.5 * (w0 + w1) * dt
                self._net_work += work
                if work > 0:                        # non-regenerative
                    self.motor_work += work
                    drawn += work / self.cfg.energy.motor_efficiency
            left = self.energy_left - drawn
            self.energy_left = left if left > 0.0 else 0.0

        if steps % self.check_every == 0:
            self._check()
        if steps >= self._last_step and not self.done:
            self._finish("time limit")

    def _flex(self, t: float, settling: bool, powered: bool) -> float:
        """Move every muscle's aim. Returns the energy this takes from the battery, J.

        Muscles hold their relaxed pose while the machine settles, and go limp when the battery is empty.
        """
        drawn, awake, efficiency = 0.0, powered or settling, self.cfg.energy.motor_efficiency
        for (m, constraint, a, b, amplitude, omega, phase, rest, up, down, most, reach, stiffness, half,
             steady) in self._flexing:
            angle, old = _angle(b) - _angle(a), m.aim
            if settling:
                drive = 0.0
            elif steady:
                drive = amplitude * _sin(omega * t + phase)
            else:
                m.shift += omega * (m.pace - 1.0) * self.dt
                drive = amplitude * _sin(omega * t + phase + m.shift) + m.push
                drive = min(1.0, max(-1.0, drive))
            turn = rest + drive * (up if drive > 0 else down) - old
            aim = old + (most if turn > most else turn if turn > -most else -most)
            if not awake:
                reach = 0.0
            pull = aim - angle
            aim = angle + (reach if pull > reach else pull if pull > -reach else -reach)   # never more than its full torque
            work = half * ((angle - aim) ** 2 - (angle - old) ** 2)
            self._net_work += work
            if work > 0 and not settling:                           # non-regenerative
                self.motor_work += work
                drawn += work / efficiency
            m.aim, m.torque = aim, stiffness * (aim - angle)
            _relax(constraint, -aim)
        return drawn

    def _finish(self, reason: str, valid: bool = True, success: bool = False) -> None:
        self.done, self.reason, self.valid, self.success = True, reason, valid, success

    def _shake(self) -> None:
        """Move on to the next push of the earthquake, after booking the work done by the last one."""
        now, (ax, ay), (x, y) = self.com(), self.sway, self._swayed_at
        self._net_work += self.mass * (ax * (now[0] - x) + ay * (now[1] - y))
        g = self.scenario.gravity
        sx, sy = self.scenario.quake.sway(self.time)
        self.sway, self._swayed_at = (g * sx, g * sy), now
        self.space.gravity = g * sx, g * sy - g

    def _check(self) -> None:
        """Integrity audit, then termination conditions."""
        p, terrain = self.cfg.physics, self.scenario.terrain
        fastest = 0.0
        lowest_allowed, highest_allowed = self._clear_height, self._roof_depth
        for body, corners in self._corners:
            v, position = lib.cpBodyGetVelocity(body), lib.cpBodyGetPosition(body)
            x, y, angle, vx, vy = position.x, position.y, _angle(body), v.x, v.y
            speed = math.sqrt(vx * vx + vy * vy)
            if not math.isfinite(speed + x + y + lib.cpBodyGetAngularVelocity(body)):
                return self._finish("non-finite state", valid=False)
            if speed > fastest:
                fastest = speed
            c, s = math.cos(angle), _sin(angle)
            for u, w in corners:
                height = y + s * u + c * w
                if height < lowest_allowed and terrain.deeper(
                        x + c * u - s * w, height, p.max_penetration):
                    return self._finish("ground penetration", valid=False)
                if height > highest_allowed and terrain.buried(x + c * u - s * w, height, p.max_penetration):
                    return self._finish("roof penetration", valid=False)
        self.max_speed = max(self.max_speed, fastest)
        if fastest > p.max_body_speed:
            return self._finish("excessive speed", valid=False)
        for a, b, la, lb in self._pivots:
            here, there = lib.cpBodyLocalToWorld(a, la), lib.cpBodyLocalToWorld(b, lb)
            if math.hypot(here.x - there.x, here.y - there.y) > p.max_joint_error:
                return self._finish("joint separated", valid=False)
        if self.scenario.quake and self.steps >= self.settle_steps:
            self._shake()
        # Energy can only enter through motors, or from shaking ground. Track the lowest value of (E - work); any rise
        # above it was created by the solver.
        balance = self.mechanical_energy() - self._net_work
        self._energy_floor = min(self._energy_floor, balance)
        self.energy_excess = max(self.energy_excess, balance - self._energy_floor)
        if self.energy_excess > p.energy_tolerance:
            return self._finish("unexplained energy gain", valid=False)

        if self.settling or self.steps < self.settle_steps:
            return
        if self.cfg.energy.ground_drain and self.energy_left > 0 and self.space.shape_query(self._first):
            self.energy_left = max(0.0, self.energy_left
                                   - self.cfg.energy.ground_drain * self.check_every * self.dt)
        if self.challenge.vertical:
            self._leap = max(self._leap, self.clearance() + self._upswing())
        moved, patience = self.displacement(), self.cfg.challenge.patience
        if moved > self._furthest + self.cfg.challenge.stride:
            self._furthest, self._furthest_at = moved, self.time
        if moved >= self.challenge.target:
            self._finish("target reached", success=True)
        elif moved < -self.challenge.target:
            self._finish("left the arena")
        elif terrain.abyss > -math.inf and self.com()[1] < terrain.abyss:
            self._finish("fell")
        elif patience and self.time - self._furthest_at > patience:
            self._finish("stuck")
        elif self.energy_left <= 0 and (self.cfg.energy.terminate_when_exhausted or fastest < 1e-3):
            self._finish("energy exhausted")

    def result(self) -> TrialResult:
        moved = self.displacement() if self.valid else 0.0
        return TrialResult(self.valid, self.reason, self.success, self.challenge.progress(moved),
                           moved, self.energy_used, self.motor_work, self.time, self.mass,
                           len(self.bodies), self.phenotype.motors, self.max_speed,
                           self.energy_excess)

    def run(self) -> TrialResult:
        while not self.done:
            self.step()
        return self.result()
