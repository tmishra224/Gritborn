"""Versioned JSON storage for experiments (gzip) and metrics (CSV)."""
from __future__ import annotations

import csv
import gzip
import json
import os
from pathlib import Path
from typing import Any

from ..core.config import ExperimentConfig
from ..evolution.engine import Evolution, Individual
from ..evolution.evaluation import Evaluation, Evaluator
from ..genetics.genome import Genome, IdAllocator
from ..genetics.lineage import Lineage

CHECKPOINT_VERSION = 1


def save(evo: Evolution, path: str | Path) -> Path:
    """Write atomically, so an interrupted save cannot corrupt an earlier checkpoint."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": CHECKPOINT_VERSION,
        "config": evo.cfg.to_dict(),
        "generation": evo.generation,
        "next_gene": evo.gene_ids.next_id,
        "next_organism": evo.organism_ids.next_id,
        "population": [{"id": i.id, "genome": i.genome.to_dict(),
                        "evaluation": i.evaluation.to_dict()} for i in evo.population],
        "archive": [{"niche": key, "id": i.id, "genome": i.genome.to_dict(),
                     "evaluation": i.evaluation.to_dict()} for key, i in evo.archive.items()],
        "lineage": evo.lineage.to_list(),
        "history": evo.history,
        "champions": evo.champions,
        "extinctions": evo.extinctions,
        "evaluations": evo.evaluations,
        "trials": evo.trials,
        "must_reevaluate": evo.must_reevaluate,
    }
    temporary = path.with_name(path.name + ".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8", compresslevel=4) as f:
        json.dump(data, f)
    os.replace(temporary, path)
    return path


def load(path: str | Path, evaluator: Evaluator | None = None) -> Evolution:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("version") != CHECKPOINT_VERSION:
        raise ValueError(f"unsupported checkpoint version {d.get('version')!r}")
    # Older saves must continue under the rules they began with.
    d["config"]["evolution"].setdefault("diversity", "none")
    d["config"]["evolution"].setdefault("lean", False)
    d["config"]["evolution"].setdefault("fine_from", 0)
    d["config"]["challenge"].setdefault("starts", 1)
    d["config"]["challenge"].setdefault("proof_starts", 0)
    d["config"]["body"].setdefault("sensors", False)
    evo = Evolution(ExperimentConfig.from_dict(d["config"]), evaluator)
    evo.generation = d["generation"]
    evo.gene_ids = IdAllocator(d["next_gene"])
    evo.organism_ids = IdAllocator(d["next_organism"])

    def individual(i: dict[str, Any]) -> Individual:
        return Individual(i["id"], Genome.from_dict(i["genome"]),
                          Evaluation.from_dict(i["evaluation"]))
    evo.population = [individual(i) for i in d["population"]]
    evo.archive = {tuple(i["niche"]): individual(i) for i in d.get("archive", [])}
    evo.lineage = Lineage.from_list(d["lineage"])
    # JSON turns integer keys into strings.
    added_later = dict.fromkeys(("species", "trials", "best_passed", "best_starts"))
    evo.history = [{**added_later, **h, "components": {int(k): v for k, v in h["components"].items()}}
                   for h in d["history"]]
    evo.champions = d["champions"]
    evo.extinctions = [tuple(x) for x in d["extinctions"]]
    evo.evaluations = d["evaluations"]
    evo.trials = d.get("trials", evo.evaluations * evo.cfg.challenge.environments)
    evo.must_reevaluate = d["must_reevaluate"]
    return evo


def write_metrics(history: list[dict[str, Any]], path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(history[0]))
        writer.writeheader()
        for row in history:
            writer.writerow({k: json.dumps(v) if isinstance(v, dict) else v
                             for k, v in row.items()})
