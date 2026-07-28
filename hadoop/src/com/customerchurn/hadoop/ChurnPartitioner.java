package com.customerchurn.hadoop;

import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapred.JobConf;
import org.apache.hadoop.mapred.Partitioner;

/**
 * Deterministic partition mapping for the Concept 1 Hadoop Streaming jobs.
 *
 * C2 uses fixed reducer lanes RESULT -> R0, RISK -> R1, DETAIL -> R2.
 * C1 keeps REJECTED and COUNTER on dedicated lanes while hashing SCORED by
 * customerID so duplicates always reach the same reducer.
 */
public final class ChurnPartitioner implements Partitioner<Text, Text> {
    @Override
    public void configure(JobConf job) {
        // The partition contract is static and does not require job settings.
    }

    @Override
    public int getPartition(Text key, Text value, int numberOfPartitions) {
        if (numberOfPartitions <= 1) {
            return 0;
        }

        String compositeKey = key.toString();
        int separator = compositeKey.indexOf('|');
        String recordType = separator >= 0
            ? compositeKey.substring(0, separator)
            : compositeKey;
        String recordKey = separator >= 0
            ? compositeKey.substring(separator + 1)
            : "";

        switch (recordType) {
            case "RESULT":
                return 0;
            case "RISK":
                return Math.min(1, numberOfPartitions - 1);
            case "DETAIL":
                return Math.min(2, numberOfPartitions - 1);
            case "REJECTED":
                return Math.min(1, numberOfPartitions - 1);
            case "COUNTER":
                return Math.min(2, numberOfPartitions - 1);
            case "SCORED":
                return (recordKey.hashCode() & Integer.MAX_VALUE) % numberOfPartitions;
            default:
                return (compositeKey.hashCode() & Integer.MAX_VALUE)
                    % numberOfPartitions;
        }
    }
}
