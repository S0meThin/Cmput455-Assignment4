Assignment 4

Team members:

Oleh Stepuniak - 1932338
Markus Henze - 1785604

Our approach:

We started with just implementing a basic MCTS player. We then also created a greedy player
which just chose the move that maximizes the amount gained with no search at all. We found 
that while the MCTS player beat both of the flatMC and negamax players it lost to the greedy 
player every time. We then made a series of improvements to the MCTS player: 
1) We replaced the random simulations with epsilon-greedy simulations.
2) We added move ordering for the MCTS expand step.
3) Instead of rebuilding the search tree each move we reused it between moves.
4) We replaced the simple win or loss value that we backpropagated with a reward value based on the final score difference.
5) Other optimizations that sped up the code and allowed us to run more simulations in the same amount of time.
With all these improvements we found the MCTS player was able to consistently beat the greedy player and other players we made for testing.
