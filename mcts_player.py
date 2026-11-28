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
    """A MCTS Node."""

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
        highest_value = -1
        best_child = None
        for move, child in self.children.items():
            win_rate = child.num_wins / child.num_visits
            child_num_visits = child.num_visits
            parent_num_visits = child.parent.num_visits

            UCT = win_rate + C * \
                math.sqrt(math.log(parent_num_visits) / child_num_visits)

            if UCT > highest_value:
                best_child = child
                highest_value = UCT

        return best_child


# MCTS Player
class Player(CommandInterface):
    def __init__(self) -> None:
        super().__init__()

    def mcts_select(self, node: Node):
        """Start from a node and keep picking its best child, stop when 
        you reach a node that needs to be expanded or a terminal node."""
        while len(node.children) > 0 and len(node.untried_moves) == 0:
            node = node.get_best_child()

        return node

    def mcts_expand(self, node: Node):
        """Expands a node by adding one child."""
        # Check if the node has already been fully expanded
        if len(node.untried_moves) == 0:
            return node

        # Choose the first untried move
        move = node.untried_moves.pop(0)
        # Copy the game state and play the move
        state_copy = node.state.copy()
        state_copy.play_move(move)
        # Create the new child
        child = Node(state_copy, node)
        # Update the parent
        node.children[move] = child

        # Return the child
        return child

    def mcts_simulate(self, node: Node):
        """Run a rollout from the current node to the terminal node. Return the winner."""
        # Make a copy of the state to run the simulation on
        state_copy = node.state.copy()
        # Play random moves until the game is over
        while not state_copy.game_over():
            # Choose a random move
            moves = state_copy.legal_moves()
            move = random.choice(moves)
            # Play the move
            state_copy.play_move(move)

        # Return the winner
        return state_copy.winner()

    def mcts_backprop(self, node: Node, winner):
        """Propagate the winner from the simulation back up through the tree by updating nodes."""
        while node is not None:
            node.num_visits += 1
            # Only update the win count on nodes that correspond to the winning colour
            if node.parent is not None and node.parent.state.toplay == winner:
                node.num_wins += 1

            node = node.parent

    def cmd_genmove(self, args: str) -> bool:
        if self.game is None:
            print_error("no game started")
            return False
        moves = self.game.legal_moves()
        if not moves:
            print_error("no legal moves")
            return False

        # MCTS loop

        # Create the root node
        state_copy = self.game.copy()
        root = Node(state_copy)

        deadline = time.time() + GENMOVE_TIME
        while time.time() < deadline:
            # Run MCTS until we run out of time
            # 1. Select
            node = self.mcts_select(root)
            # 2. Expand
            node = self.mcts_expand(node)
            # 3. Simulate
            winner = self.mcts_simulate(node)
            # 4. Backprop
            self.mcts_backprop(node, winner)

        # Choose the move from the most visited child
        max_visits = -1
        selected_child = None
        selected_move = None
        for move, child in root.children.items():
            if child.num_visits > max_visits:
                selected_move = move
                selected_child = child
                max_visits = child.num_visits

        print_error(
            f"Selected move - {selected_move}: winrate: {selected_child.num_wins / selected_child.num_visits}, visits: {selected_child.num_visits}")
        self.game.play(selected_move)
        print(selected_move)
        return True


if __name__ == "__main__":
    interface = Player()
    interface.main_loop()
