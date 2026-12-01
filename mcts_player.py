# MCTS player for assignment 4

# Improvment Ideas:
# - Use an e-greedy policy for the simulations [DONE]
# - Increase the time limit
# - Speed up the code
# - Find a better C value
# - Use score difference for backprop rather than win/loss [DONE]
# - Move ordering [DONE]
# - Use the same tree between moves instead of rebuilding [DONE]
# - Try using an exact solver at the end

import random
import time
import math

from heapgo import *  # the Heap Go game and command interface

# ---------------------------------------------------------------------------
# MCTS player settings
# ---------------------------------------------------------------------------
GENMOVE_TIME = 25.0  # seconds of simulations per genmove
C = math.sqrt(2)  # Exploration constant for UCT
e = 0.10  # epsilon for e-greedy simulations


# MCTS Node
class Node:
    """A MCTS Node."""

    def __init__(self, state: HeapGo, parent=None):
        self.parent = parent
        # Dictionary of children and what move leads to each
        self.children = {}
        self.num_visits = 0
        # A win for a child counts for the player who made the move creating the child
        self.total_reward = 0
        self.state = state
        self.untried_moves = self.state.legal_moves()

    def get_best_child(self):
        """Return the nodes child with the highest UCT value."""
        highest_value = float('-inf')
        best_child = None
        for move, child in self.children.items():
            if child.num_visits == 0:
                return child

            avg_reward = child.total_reward / child.num_visits
            child_num_visits = child.num_visits
            parent_num_visits = child.parent.num_visits

            UCT = avg_reward + C * \
                math.sqrt(math.log(parent_num_visits) / child_num_visits)

            if UCT > highest_value:
                best_child = child
                highest_value = UCT

        return best_child


# MCTS Player
class Player(CommandInterface):
    """A HeapGo player implementing MCTS."""

    def __init__(self) -> None:
        self.MCTS_root = None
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

        # Choose the best move greedily
        move = self.greedy_choice(node.untried_moves, node.state)
        node.untried_moves.remove(move)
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
        # Play e-greedy moves until the game is over
        while not state_copy.game_over():
            moves = state_copy.legal_moves()
            # With probability e choose a random move
            if random.random() < e:
                # Choose a random move
                move = random.choice(moves)
            # With probability 1-e choose a greedy move
            else:
                move = self.greedy_choice(moves, state_copy)
            # Play the move
            state_copy.play_move(move)

        # Return the score
        return state_copy.score.copy()

    def mcts_backprop(self, node: Node, final_scores):
        """Propagate the winner from the simulation back up through the tree by updating nodes."""
        while node is not None:
            node.num_visits += 1
            # Only update the win count on nodes that correspond to the winning colour
            if node.parent is not None:
                player = node.parent.state.toplay
                difference = final_scores[player] - \
                    final_scores[opponent(player)]

                reward = difference / \
                    (abs(final_scores[player]) +
                     abs(final_scores[opponent(player)]) + 1)

                node.total_reward += reward

            node = node.parent

    def greedy_choice(self, moves: list, state: HeapGo):
        """Return the move that gives us the most points."""
        highest_score = -1
        greedy_move = moves[0]
        for move in moves:
            score = self.evaluate_move(state.heaps[move], state.toplay)
            if score > highest_score:
                greedy_move = move
                highest_score = score

        return greedy_move

    def evaluate_move(self, heap: list, colour: str) -> int:
        """Return the score from playing a move."""
        score = 0
        index = -1
        # Count all your color tokens and 1 of your opponents
        while (index*-1) <= len(heap):
            score += heap[index][1]
            if heap[index][0] != colour:
                break
            index -= 1

        return score

    def compare_states(self, state1, state2):
        """Verify if two states are equal or not."""
        equal = (state1.heaps == state2.heaps
                 and state1.toplay == state2.toplay
                 and state1.score == state2.score)
        return equal

    def cmd_genmove(self, args: str) -> bool:
        """Make a move according to MCTS."""
        if self.game is None:
            print_error("no game started")
            return False
        moves = self.game.legal_moves()
        if not moves:
            print_error("no legal moves")
            return False

        # MCTS loop

        # Reset the root node if it is not valid
        if (self.MCTS_root is not None
                and not self.compare_states(self.MCTS_root.state, self.game)):
            self.MCTS_root = None

        # Create the root node if it does not exists
        if self.MCTS_root is None:
            state_copy = self.game.copy()
            self.MCTS_root = Node(state_copy)

        print_error(
            f"The root has been visited {self.MCTS_root.num_visits} times.")

        deadline = time.time() + GENMOVE_TIME
        while time.time() < deadline:
            # Run MCTS until we run out of time
            # 1. Select
            node = self.mcts_select(self.MCTS_root)
            # 2. Expand
            node = self.mcts_expand(node)
            # 3. Simulate
            final_scores = self.mcts_simulate(node)
            # 4. Backprop
            self.mcts_backprop(node, final_scores)

        # Choose the move from the most visited child
        max_visits = -1
        selected_child = None
        selected_move = None
        for move, child in self.MCTS_root.children.items():
            if child.num_visits > max_visits:
                selected_move = move
                selected_child = child
                max_visits = child.num_visits

        print_error(
            f"Selected move - {selected_move}: avg reward: {(selected_child.total_reward / selected_child.num_visits):.4f}, visits: {selected_child.num_visits}")

        # Play the move
        self.game.play(selected_move)
        print(selected_move)

        # Update the root node
        self.MCTS_root = selected_child
        self.MCTS_root.parent = None

        return True

    def cmd_play(self, args: str) -> bool:
        if super().cmd_play(args):
            heap_number = parse_heap_number(args)
            if self.MCTS_root is None:
                pass
            # Check if the move was one of the roots children
            elif heap_number in self.MCTS_root.children.keys():
                self.MCTS_root = self.MCTS_root.children[heap_number]
                self.MCTS_root.parent = None
            else:
                # If not clear out the old tree so it can be regenerated
                self.MCTS_root = None

            return True

        return False


if __name__ == "__main__":
    interface = Player()
    interface.main_loop()
