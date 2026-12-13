"""Mark positions at finalized contract payouts."""
from run_dual import SCALE


def cpu_mark(answer, settled):
    pnl = [scenario[1] for scenario in answer["scenarios"]]
    unknown = [set() for _ in pnl]
    for index, ticker, side, quantity in answer["positions"]:
        pay = settled.get(ticker)
        if pay is None:
            unknown[index].add(ticker)
        else:
            pnl[index] += quantity * (SCALE - pay if side else pay)
    apply_marks(answer, pnl, unknown)


def apply_marks(answer, pnl, unknown):
    answer["settled_pnl"] = [None if missing else value for value, missing in zip(pnl, unknown)]
    answer["missing_settlement"] = [sorted(x) for x in unknown]
