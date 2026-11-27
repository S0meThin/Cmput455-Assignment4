# MCTS player for assignment 4

# IN PROGRESS

import random
import time
import math

from heapgo import *  # the Heap Go game and command interface

# ---------------------------------------------------------------------------
# MCTS player settings
# ---------------------------------------------------------------------------
GENMOVE_TIME = 1.0  # seconds of simulations per genmove
C = math.sqrt(2)


# MCTS Node
class Node:
    def __init__(self, state: HeapGo, parent=None):
        self.parent = parent
        # Dictionary of children and what move leads to each
        self.children = {}
        self.num_visits = 0
        # A win for a child counts for the player who made the move creating the child
        self.num_wins = 0
        self.state = state
        self.untried_moves = self.state.legal_moves()

    def get_best_child(self):
        """Return the nodes child with the highest UCT value."""
        highest_value = 0
        best_child = None
        for move, child in self.children.items():
            win_rate = self.num_wins / self.num_visits
            child_num_visits = child.num_visits
            parent_num_visits = self.parent.num_visits

            UCT = win_rate + C * \
                math.sqrt(parent_num_visits / child_num_visits)

            if UCT > highest_value:
                best_child = child
                highest_value = UCT

        return best_child


# MCTS Player
class Player(CommandInterface):
    def __init__(self) -> None:
        super().__init__()

    def cmd_genmove(self, args: str) -> bool:
        if self.game is None:
            print_error("no game started")
            return False
        moves = self.game.legal_moves()
        if not moves:
            print_error("no legal moves")
            return False
        # you need to replace this random move by a move from your
        # own Heap Go player
        move = random.choice(moves)
        self.game.play(move)
        print(move)
        return True


if __name__ == "__main__":
    interface = Player()
    interface.main_loop()
