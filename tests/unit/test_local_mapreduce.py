from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.execution import LocalMapReduceConfig, run_local_mapreduce


class LocalMapReduceTest(unittest.TestCase):
    def _run(
        self,
        records: list[tuple[str, int]],
        *,
        max_records: int = 2,
        max_bytes: int = 4096,
        partitions: int = 2,
        combiner_enabled: bool = False,
        mapper_tasks: int = 3,
        reducer=None,
    ) -> tuple[list[tuple[str, int]], dict[str, object], Path]:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        spill_root = Path(temporary.name)
        output: list[tuple[str, int]] = []

        def mapper(record: tuple[str, int]):
            yield record

        def aggregate_values(key: str, values):
            materialized = list(values)
            if all(isinstance(value, int) for value in materialized):
                yield (key, sum(materialized))
            else:
                for value in materialized:
                    yield (key, value)

        def combine_values(_key: str, values):
            materialized = list(values)
            if all(isinstance(value, int) for value in materialized):
                yield sum(materialized)
            else:
                yield from materialized

        result = run_local_mapreduce(
            records,
            mapper=mapper,
            reducer=reducer or aggregate_values,
            output_writer=output.append,
            config=LocalMapReduceConfig(
                max_records=max_records,
                max_bytes=max_bytes,
                spill_directory=spill_root,
                mapper_task_count=mapper_tasks,
                partition_count=partitions,
                combiner_enabled=combiner_enabled,
            ),
            combiner=combine_values if combiner_enabled else None,
        )
        return output, result.counters, spill_root

    def test_flushes_at_record_limit_and_cleans_job_spills(self) -> None:
        output, counters, spill_root = self._run(
            [("a", 1), ("b", 2), ("a", 3)], max_records=1
        )
        self.assertEqual(sorted(output), [("a", 4), ("b", 2)])
        self.assertEqual(counters["flushCount"], 3)
        self.assertEqual(counters["spillCount"], 3)
        self.assertEqual(list(spill_root.iterdir()), [])

    def test_flushes_at_byte_limit(self) -> None:
        sample = json.dumps(
            {"key": "a", "partition": 0, "sequence": 0, "value": "x" * 30},
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        _, counters, _ = self._run(
            [("a", "x" * 30), ("b", "y" * 30)],
            max_records=100,
            max_bytes=len(sample) + 2,
        )
        self.assertEqual(counters["spillCount"], 2)

    def test_oversized_record_spills_immediately(self) -> None:
        output, counters, _ = self._run(
            [("huge", "x" * 500)], max_records=100, max_bytes=64
        )
        self.assertEqual(output, [("huge", "x" * 500)])
        self.assertEqual(counters["spillCount"], 1)
        self.assertEqual(counters["bufferedRecords"], 0)

    def test_multiple_partitions_and_combiner_reconcile_counters(self) -> None:
        output, counters, _ = self._run(
            [("a", 1), ("a", 2), ("b", 4), ("a", 8)],
            max_records=2,
            partitions=3,
            combiner_enabled=True,
        )
        self.assertEqual(sorted(output), [("a", 11), ("b", 4)])
        self.assertEqual(counters["inputRecords"], 4)
        self.assertEqual(counters["mapOutputRecords"], 4)
        self.assertEqual(sum(counters["partitionRecords"].values()), 4)
        self.assertEqual(counters["reducerOutputRecords"], 2)
        self.assertGreater(counters["combineInputRecords"], 0)
        self.assertGreater(counters["combineOutputRecords"], 0)
        self.assertEqual(counters["mapperTasks"], 3)
        self.assertEqual(sum(counters["mapperTaskRecords"].values()), 4)
        self.assertEqual(counters["mapperTaskRecords"], {"0": 2, "1": 1, "2": 1})

    def test_mapper_task_count_must_be_positive(self) -> None:
        with self.assertRaisesRegex(ValueError, "mapper_task_count"):
            LocalMapReduceConfig(mapper_task_count=0)

    def test_small_and_large_buffers_produce_identical_output(self) -> None:
        records = [(str(index % 7), index) for index in range(100)]
        small, _, _ = self._run(records, max_records=1, max_bytes=128)
        large, _, _ = self._run(records, max_records=1000, max_bytes=100_000)
        self.assertEqual(sorted(small), sorted(large))

    def test_reducer_gets_iterator_and_failure_cleans_only_its_job(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        unrelated = root / "unrelated-job"
        unrelated.mkdir()

        def reducer(_key, values):
            self.assertFalse(isinstance(values, list))
            next(values)
            raise RuntimeError("reducer failed")
            yield  # pragma: no cover

        with self.assertRaisesRegex(RuntimeError, "reducer failed"):
            run_local_mapreduce(
                [("a", 1), ("a", 2)],
                mapper=lambda record: (record,),
                reducer=reducer,
                output_writer=lambda _output: None,
                config=LocalMapReduceConfig(
                    max_records=1,
                    max_bytes=256,
                    spill_directory=root,
                ),
            )
        self.assertTrue(unrelated.is_dir())
        self.assertEqual(list(root.glob("local-mapreduce-*")), [])

    def test_output_is_stably_sorted_by_key(self) -> None:
        def passthrough(key, values):
            for value in values:
                yield (key, value)

        output, _, _ = self._run(
            [("b", 1), ("a", 2), ("b", 3), ("a", 4)],
            max_records=1,
            partitions=1,
            reducer=passthrough,
        )
        self.assertEqual(output, [("a", 2), ("a", 4), ("b", 1), ("b", 3)])


if __name__ == "__main__":
    unittest.main()
