# GRID12 reference traces

The independent phase PE and trace generator here are the regression oracle
used by `architecture/grid12/verification/check_model.py`. The fractional replay runs
the 12 MHz I³C pin tests. Develop new architecture in
[the PEak implementation](../../../architecture/grid12/README.md).

The [compact sequencer and early phase experiments](https://github.com/WilliamZhang20/protocol-emulator/tree/ba81a1fd18260fc8956648f680bf895f2d98f3a5/experiments/transactions)
remain reproducible in an isolated worktree with
`git worktree add --detach ../grid12-history ba81a1fd18260fc8956648f680bf895f2d98f3a5`.
