from mechgenesis.challenges.base import make_challenge
from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.randomness import stream
from mechgenesis.genetics.genome import BodyGene, Genome, IdAllocator, JointGene, random_genome
from mechgenesis.genetics.validation import is_valid
from mechgenesis.physics.world import Trial


def small_config(**evolution) -> ExperimentConfig:
    cfg = ExperimentConfig()
    cfg.evolution.population = 10
    cfg.challenge.duration = 2.0
    cfg.physics.settle_time = 0.5
    for k, v in evolution.items():
        setattr(cfg.evolution, k, v)
    return cfg


def valid_genome(seed: int, cfg: ExperimentConfig | None = None, ids=None) -> Genome:
    cfg, rng, ids = cfg or ExperimentConfig(), stream(seed, "test"), ids or IdAllocator()
    while True:
        g = random_genome(rng, ids, cfg.body)
        if is_valid(g, cfg.body):
            return g


def two_bar(**joint) -> Genome:
    """Two equal bars hinged end to end, lying straight."""
    j = dict(id=3, parent=1, child=2, parent_anchor=(1.0, 0.0), child_anchor=(-1.0, 0.0),
             angle=0.0, lower=-3.0, upper=3.0, stiffness=0.0, motor=False, max_torque=1.0,
             max_speed=5.0, amplitude=1.0, frequency=1.0, phase=0.0)
    bar = dict(length=0.5, width=0.05, thickness=0.04, material="wood")
    return Genome(1, {1: BodyGene(1, **bar), 2: BodyGene(2, **bar)}, {3: JointGene(**{**j, **joint})})


def make_trial(genome: Genome, cfg: ExperimentConfig, timestep=None) -> Trial:
    c = make_challenge(cfg)
    return Trial(genome, cfg, c, c.scenarios()[0], timestep)
