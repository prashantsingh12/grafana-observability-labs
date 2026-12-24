import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://app:8000';

export const options = {
  stages: [
    { duration: '15s', target: 5 },  // Warm-up
    { duration: '15s', target: 20 }, // Ramp to moderate load
    { duration: '15s', target: 35 }, // Ramp to peak stress
    { duration: '25s', target: 35 }, // Hold peak stress (sustained saturation)
    { duration: '15s', target: 0 },  // Cool-down
  ],
  thresholds: {
    // Exits with code 99 in CI if any threshold fails.
    http_req_duration: ['p(95)<350'],
    http_req_failed: ['rate<0.02'],
    checks: ['rate>0.98'],
  },
};

export default function () {
  const itemId = Math.floor(Math.random() * 500) + 1;
  // Static `name` tag prevents high-cardinality URL metrics in Prometheus (see Part 14).
  const res = http.get(`${BASE_URL}/items?item_id=${itemId}`, {
    tags: { name: 'GET /items' },
  });

  check(res, {
    'status is 200': (r) => r.status === 200,
  });

  sleep(0.05);
}
