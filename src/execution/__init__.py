"""Bounded-memory local MapReduce execution primitives."""

from src.execution.job_contract import LocalMapReduceConfig
from src.execution.local_mapreduce import LocalMapReduceResult, run_local_mapreduce

__all__ = ["LocalMapReduceConfig", "LocalMapReduceResult", "run_local_mapreduce"]
