# Lab 04: USE Method PromQL Cheatsheet (Node Exporter + cAdvisor)

Copy-paste these queries into **Prometheus UI** (`http://localhost:9090`) or **Grafana Explore** (`http://localhost:3000`).
In Grafana dashboards, replace `[1m]` with `[$__rate_interval]` so panels stay portable across scrape intervals.

## Host Metrics (Node Exporter)

| Resource | USE Pillar | PromQL Query |
|---|---|---|
| **CPU** | Utilization (%) | `100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[1m])) * 100)` |
| **CPU** | Saturation (Load vs Cores) | `node_load1 / count(node_cpu_seconds_total{mode="idle"})` |
| **Memory** | Utilization (%) | `100 * (1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes))` |
| **Memory** | Saturation (Swap Used %) | `100 * (1 - (node_memory_SwapFree_bytes / clamp_min(node_memory_SwapTotal_bytes, 1)))` |
| **Disk** | Utilization (Root % Used) | `100 * (1 - (node_filesystem_avail_bytes{mountpoint="/",fstype!="rootfs"} / node_filesystem_size_bytes{mountpoint="/",fstype!="rootfs"}))` |
| **Disk** | Saturation (I/O Busy %) | `100 * max by (device) (rate(node_disk_io_time_seconds_total[1m]))` |
| **Network** | Errors (Packet Drops/s) | `sum by (device) (rate(node_network_receive_drop_total[1m]) + rate(node_network_transmit_drop_total[1m]))` |

## Container Metrics (cAdvisor)

| Resource | USE Pillar | PromQL Query |
|---|---|---|
| **CPU** | Utilization (% of 1 Core) | `sum by (name) (rate(container_cpu_usage_seconds_total{name!=""}[1m])) * 100` |
| **CPU** | Saturation (CFS Throttled %) | `100 * sum by (name) (rate(container_cpu_cfs_throttled_periods_total{name!=""}[1m])) / clamp_min(sum by (name) (rate(container_cpu_cfs_periods_total{name!=""}[1m])), 0.001)` |
| **Memory** | Utilization (Working Set) | `container_memory_working_set_bytes{name!=""}` |
| **Memory** | Saturation (% of Cgroup Limit) | `100 * container_memory_working_set_bytes{name!=""} / clamp_min(container_spec_memory_limit_bytes{name!=""}, 1)` |
| **Network** | Errors (Dropped Packets/s) | `sum by (name) (rate(container_network_receive_errors_total{name!=""}[1m]) + rate(container_network_transmit_errors_total{name!=""}[1m]))` |
