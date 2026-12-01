# CMPUT 455 Assignment 4 - speed benchmark for mcts_player.py
#
# Usage (run from the assignment folder):
#   python3 benchmark.py --save     measure and store the results as the baseline
#   python3 benchmark.py            measure again and compare with the baseline
# Options:
#   --time SECONDS      search time per speed run (default: mcts_player.GENMOVE_TIME)
#   --repeats N         speed runs per position, the median is used (default 3)
#   --player FILE.py    player module to benchmark (default mcts_player.py)
#
# Two things are measured on fixed positions (start, middle and late game of
# heapgo1-3; middle/late are reached by deterministic greedy play):
#
# 1. SPEED: MCTS iterations per second, using a fresh tree each run.
#
# 2. SAME BEHAVIOUR: with a fixed random seed and a fixed number of iterations,
#    a fingerprint of the root's statistics (each child's visits and total
#    reward). An optimisation that does "everything the same, just faster"
#    must reproduce the baseline fingerprint exactly.
#    The fingerprint will legitimately change if you change the order or number
#    of random calls (e.g. random.choice on a list in a different order), or the
#    order of floating point operations in the reward.
#
# The benchmark drives the search itself, exactly like cmd_genmove's loop,
# so it needs these to keep their names and arguments:
#   Node(state), Player.mcts_select(root), Player.mcts_expand(node),
#   Player.mcts_simulate(node), Player.mcts_backprop(node, result)

import argparse
import hashlib
import importlib
import json
import os
import random
import statistics
import time

from heapgo import HeapGo, parse_heaps, parse_komi

BASELINE_FILE = "benchmark_baseline.json"
FINGERPRINT_SEED = 455
FINGERPRINT_ITERATIONS = 200
POSITION_FILES = ["heapgo1.txt", "heapgo2.txt", "heapgo3.txt"]
STAGES = [("start", 1.0), ("middle", 0.5), ("late", 0.15)]  # fraction of tokens left


# ---------------------------------------------------------------------------
# Fixed test positions
# ---------------------------------------------------------------------------
def read_first_position(path):
    with open(path) as f:
        for line in f:
            if line.startswith("heapgo"):
                parts = line.split(maxsplit=2)
                return HeapGo(parse_komi(parts[1]), parse_heaps(parts[2]))
    raise ValueError("no heapgo command in " + path)


def tokens_left(game):
    return sum(len(heap) for heap in game.heaps)


def greedy_move(game):
    """Deterministic greedy move: first move with the largest immediate gain."""
    best_move, best_gain = None, -1
    for move in game.legal_moves():
        taken, gained = game.play_move(move)
        game.undo_move(move, taken, gained)
        if gained > best_gain:
            best_move, best_gain = move, gained
    return best_move


def make_positions():
    positions = []
    for path in POSITION_FILES:
        start = read_first_position(path)
        total = tokens_left(start)
        game = start.copy()
        for stage, fraction in STAGES:
            while tokens_left(game) > fraction * total and not game.game_over():
                game.play(greedy_move(game))
            positions.append(("{} {}".format(path.split(".")[0], stage), game.copy()))
    return positions


# ---------------------------------------------------------------------------
# Driving the search like cmd_genmove does
# ---------------------------------------------------------------------------
def iterate(player, root):
    node = player.mcts_select(root)
    node = player.mcts_expand(node)
    result = player.mcts_simulate(node)
    player.mcts_backprop(node, result)


def speed_run(module, game, seconds):
    player = module.Player()
    root = module.Node(game.copy())
    iterations = 0
    deadline = time.time() + seconds
    while time.time() < deadline:
        iterate(player, root)
        iterations += 1
    return iterations / seconds


def child_reward(child):
    for name in ("total_reward", "num_wins"):
        if hasattr(child, name):
            return getattr(child, name)
    return None


def fingerprint(module, game):
    random.seed(FINGERPRINT_SEED)
    player = module.Player()
    root = module.Node(game.copy())
    for _ in range(FINGERPRINT_ITERATIONS):
        iterate(player, root)
    stats = sorted((move, child.num_visits, repr(child_reward(child)))
                   for move, child in root.children.items())
    text = repr((root.num_visits, stats))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true",
                        help="store these results as the baseline")
    parser.add_argument("--time", type=float, default=None)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--player", default="mcts_player.py")
    args = parser.parse_args()

    module = importlib.import_module(os.path.splitext(args.player)[0])
    seconds = args.time if args.time is not None else module.GENMOVE_TIME

    baseline = None
    if not args.save and os.path.exists(BASELINE_FILE):
        with open(BASELINE_FILE) as f:
            baseline = json.load(f)
        if baseline.get("seconds") != seconds:
            print("Note: baseline used {}s per run, this run uses {}s".format(
                baseline.get("seconds"), seconds))

    print("Benchmarking {}: {}s per run, {} runs per position\n".format(
        args.player, seconds, args.repeats))
    header = "{:<17}{:>12}".format("position", "iter/sec")
    if baseline:
        header += "{:>12}{:>9}   {}".format("baseline", "speedup", "same behaviour?")
    else:
        header += "   fingerprint"
    print(header)
    print("-" * len(header))

    results = {}
    for name, game in make_positions():
        rates = [speed_run(module, game, seconds) for _ in range(args.repeats)]
        rate = statistics.median(rates)
        fp = fingerprint(module, game)
        results[name] = {"rate": rate, "fingerprint": fp}
        line = "{:<17}{:>12.0f}".format(name, rate)
        if baseline and name in baseline["positions"]:
            old = baseline["positions"][name]
            same = "yes" if old["fingerprint"] == fp else "NO - DIFFERENT"
            line += "{:>12.0f}{:>8.2f}x   {}".format(
                old["rate"], rate / old["rate"], same)
        else:
            line += "   " + fp
        print(line, flush=True)

    rates = [r["rate"] for r in results.values()]
    print("-" * len(header))
    total = "{:<17}{:>12.0f}".format("geometric mean", statistics.geometric_mean(rates))
    if baseline:
        old_rates = [baseline["positions"][n]["rate"] for n in results
                     if n in baseline["positions"]]
        old_mean = statistics.geometric_mean(old_rates)
        total += "{:>12.0f}{:>8.2f}x".format(
            old_mean, statistics.geometric_mean(rates) / old_mean)
        all_same = all(baseline["positions"].get(n, {}).get("fingerprint") ==
                       r["fingerprint"] for n, r in results.items())
        total += "   " + ("all identical" if all_same else "SOME DIFFER")
    print(total)

    if args.save:
        with open(BASELINE_FILE, "w") as f:
            json.dump({"seconds": seconds, "player": args.player,
                       "positions": results}, f, indent=2)
        print("\nBaseline saved to {}".format(BASELINE_FILE))
    elif baseline is None:
        print("\nNo baseline yet: run with --save to store one.")


if __name__ == "__main__":
    main()
