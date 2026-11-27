# Greedy player that takes the move that minimizes the points the opponent can get on the next turn

## CURRENTLY BROKEN


from heapgo import *  # the Heap Go game and command interface


class Player(CommandInterface):
    def __init__(self) -> None:
        super().__init__()
        # you can add your own initialisation here

# ============================================================================
# You need to implement or modify the following methods.
# ============================================================================
    def cmd_genmove(self, args: str) -> bool:
        if self.game is None:
            print_error("no game started")
            return False
        moves = self.game.legal_moves()
        if not moves:
            print_error("no legal moves")
            return False

        # Always take the move that minimizes the amount of points the opponent can get on the next turn
        best_moves = []
        player_score = []
        player_score_all = []
        max_opponent_points = 0
        game_copy = self.game.copy()
        for move in moves:
            # Play the move
            taken, score = game_copy.play_move(move)
            player_score_all.append(score)
            # Simulate all moves the opponent can make
            opponent_moves = game_copy.legal_moves()
            for opp_move in opponent_moves:
                # Play the opponent move
                opp_taken, opp_score = game_copy.play_move(opp_move)
                if opp_score < max_opponent_points:
                    max_opponent_points = opp_score
                    best_moves.clear()
                    best_moves.append(move)
                    player_score.clear()
                    player_score.append(score)
                elif opp_score == max_opponent_points:
                    best_moves.append(move)
                    player_score.append(score)
                # Undo the opponent move
                game_copy.undo_move(opp_move, opp_taken, opp_score)
            # Undo the move
            game_copy.undo_move(move, taken, score)

        # If best moves is empty meaning it is the end of the game and none of the moves give the opponent any points just pick the best move for the player
        if len(best_moves) == 0:
            best_moves = moves
            player_score = player_score_all

        # Break ties by choosing the move that maximizes player score
        selected_move = best_moves[0]
        if len(best_moves) > 1:
            max_player_score = 0
            for i in range(len(best_moves)):
                if player_score[i] > max_player_score:
                    max_player_score = player_score[i]
                    selected_move = best_moves[i]

        self.game.play(selected_move)
        print(selected_move)
        return True
# ============================================================================
# End of functions requiring implementation
# ============================================================================


if __name__ == "__main__":
    interface = Player()
    interface.main_loop()
