#!/usr/bin/env python3
"""Run a single verified htdemucs checkpoint with PyTorch weights-only loading."""

import argparse
import hashlib
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np
import torch
from demucs.htdemucs import HTDemucs
from demucs.separate import main


def run():
    cli = argparse.ArgumentParser()
    cli.add_argument("--repo", required=True, type=Path)
    cli.add_argument("-o", required=True)
    cli.add_argument("-n", choices=["htdemucs"], required=True)
    cli.add_argument("--two-stems", choices=["vocals"], required=True)
    cli.add_argument("-j", choices=["0"])
    cli.add_argument("-d", choices=["cpu"])
    cli.add_argument("source")
    args = cli.parse_args()
    filename = "955717e8-8726e21a.th"
    expected = "8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4"
    torch.set_num_threads(2)
    with tempfile.TemporaryDirectory(dir=args.o) as folder:
        repo = Path(folder)
        weights = (args.repo / filename).read_bytes()
        if hashlib.sha256(weights).hexdigest() != expected:
            cli.error("Invalid checkpoint digest")
        (repo / filename).write_bytes(weights)
        del weights
        (repo / "htdemucs.yaml").write_text('models: ["955717e8"]')
        safe = [
            HTDemucs,
            Fraction,
            np.dtype,
            type(np.dtype("float64")),
            type(np.dtype("float32")),
            (np._core.multiarray.scalar, "numpy.core.multiarray.scalar"),
        ]
        with torch.serialization.safe_globals(safe):
            main(
                [
                    "--repo",
                    str(repo),
                    "-n",
                    "htdemucs",
                    "--two-stems",
                    "vocals",
                    "-d",
                    "cpu",
                    "--shifts",
                    "0",
                    "-j",
                    "0",
                    "-o",
                    args.o,
                    args.source,
                ]
            )


if __name__ == "__main__":
    run()
