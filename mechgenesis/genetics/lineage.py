"""Ancestry records for every organism that ever lived in an experiment."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .genome import Genome


@dataclass
class Record:
    id: int
    parents: list[int]
    born: int                        # generation
    founder: int                     # id of the original ancestor
    mutations: list[tuple[str, str]] = field(default_factory=list)
    fitness: float | None = None
    displacement: float | None = None
    genome: Genome | None = None     # dropped once the line has no living or champion descendant


class Lineage:
    def __init__(self) -> None:
        self.records: dict[int, Record] = {}

    def add(self, record: Record) -> None:
        self.records[record.id] = record

    def ancestry(self, organism: int) -> list[Record]:
        """The organism, then its parent, back to its founder."""
        chain = [self.records[organism]]
        while chain[-1].parents:
            chain.append(self.records[chain[-1].parents[0]])
        return chain

    def prune(self, keep: list[int]) -> None:
        """Forget genomes of organisms that are not ancestors of anything in `keep`.

        The records themselves stay, so history remains complete.
        """
        wanted: set[int] = set()
        stack = list(keep)
        while stack:
            i = stack.pop()
            if i not in wanted:
                wanted.add(i)
                stack.extend(self.records[i].parents)
        for r in self.records.values():
            if r.genome is not None and r.id not in wanted:
                r.genome = None

    def to_list(self) -> list[dict[str, Any]]:
        out = []
        for r in self.records.values():
            genome, r.genome = r.genome, None
            d = asdict(r)
            r.genome = genome
            d["genome"] = genome.to_dict() if genome else None
            out.append(d)
        return out

    @classmethod
    def from_list(cls, data: list[dict[str, Any]]) -> "Lineage":
        lineage = cls()
        for d in data:
            lineage.add(Record(**{
                **d, "mutations": [tuple(m) for m in d["mutations"]],
                "genome": Genome.from_dict(d["genome"]) if d["genome"] else None}))
        return lineage
