"""A minimal execution framework, to show what a framework does with the library.

It loads nothing and decides everything the library deliberately leaves open:
the Test, the records, ordering, parallelism and distinct-tuple aggregation.
It is an example, not part of the package.
"""

import multiprocessing
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from importlib import import_module
from typing import Any

from bdq_qc.ffdq import DQResponse, Registry

_registry: Registry | None = None


def _load(spec: str) -> Callable[..., Registry]:
    module, _, name = spec.partition(":")
    return getattr(import_module(module), name)  # type: ignore[no-any-return]


def _init_worker(spec: str, argument: str) -> None:
    global _registry
    _registry = _load(spec)(argument)


def _work(label: str, values: tuple[str | None, ...], terms: tuple[str, ...]) -> DQResponse[Any]:
    assert _registry is not None
    return _registry.run_test(label, dict(zip(terms, values, strict=True)))


def run(
    label: str,
    records: Sequence[Mapping[str, str | None]],
    spec: str,
    argument: str,
    mode: str = "sequential",
    start_method: str = "spawn",
    distinct: bool = False,
    workers: int = 2,
) -> list[DQResponse[Any]]:
    """Run one SingleRecord Test over records; one Response per record, in order.

    ``spec`` is ``"module:function"``, a callable that builds a bound registry
    from ``argument``; every worker thread or process builds its own, so no
    client is ever pickled. With ``distinct`` the Test runs once per distinct
    tuple of declared values and the Responses are exploded back to records.
    """
    builder = _load(spec)
    local = builder(argument)
    info = local.info(label)
    terms = tuple(a.term for a in info.arguments if a.role != "Parameter")
    tuples = [tuple(record.get(term) for term in terms) for record in records]
    work = list(dict.fromkeys(tuples)) if distinct else tuples

    if mode == "sequential":
        answers = [local.run_test(label, dict(zip(terms, t, strict=True))) for t in work]
    elif mode == "threads":
        with ThreadPoolExecutor(workers) as pool:
            answers = list(
                pool.map(lambda t: local.run_test(label, dict(zip(terms, t, strict=True))), work)
            )
    elif mode == "processes":
        context = multiprocessing.get_context(start_method)
        with ProcessPoolExecutor(
            workers, mp_context=context, initializer=_init_worker, initargs=(spec, argument)
        ) as pool:
            answers = list(
                pool.map(
                    _work,
                    [label] * len(work),
                    work,
                    [terms] * len(work),
                    chunksize=max(1, len(work) // (workers * 8)),
                )
            )
    else:
        raise ValueError(f"unknown mode {mode!r}")

    if not distinct:
        return answers
    by_tuple = dict(zip(work, answers, strict=True))
    return [by_tuple[t] for t in tuples]
