// How each scenario publishes commands, as arrival rates: the gateway forwards a message
// whenever someone sends it, however far behind the bot is. LOAD_RATE (commands per
// second at the peak) and LOAD_DURATION (the main phase) override the defaults.
// The api mix waits on APIs and the ,dl lane, so its defaults are a fifth of the pure ones.
const API_SHARE = __ENV.LOAD_MIX === "api" ? 0.2 : 1;
const peak = (fallback) => Number(__ENV.LOAD_RATE || fallback * API_SHARE);
const main = (fallback) => __ENV.LOAD_DURATION || fallback;

const VUS = { preAllocatedVUs: 5, maxVUs: 100, timeUnit: "1s" };
const RESTING_RATE = 1;

export const SCENARIOS = {
  // A comfortable rate held long enough to read a stable p95.
  steady: {
    executor: "constant-arrival-rate",
    rate: peak(10),
    duration: main("5m"),
    ...VUS,
  },
  // Climbs to well past what the bot answers: the knee is where replies/s stops
  // following commands/s and the round trip climbs.
  ramp: {
    executor: "ramping-arrival-rate",
    startRate: RESTING_RATE,
    stages: [{ target: peak(200), duration: main("10m") }],
    ...VUS,
  },
  // One group floods the bot, then goes quiet: how deep the backlog gets, what the
  // commands.quorum cap drops, and how long the bot takes to recover.
  spike: {
    executor: "ramping-arrival-rate",
    startRate: RESTING_RATE,
    stages: [
      { target: RESTING_RATE, duration: "30s" },
      { target: peak(100), duration: "5s" },
      { target: peak(100), duration: main("1m") },
      { target: RESTING_RATE, duration: "5s" },
      { target: RESTING_RATE, duration: "1m" },
    ],
    ...VUS,
  },
  // The steady rate while the stub fails or hangs a share of the API calls
  // (LOAD_ERROR_RATE, LOAD_TIMEOUT_RATE): the retries, the ladder and the DLQ under load.
  errors: {
    executor: "constant-arrival-rate",
    rate: peak(10),
    duration: main("5m"),
    ...VUS,
  },
  // A modest rate held for an hour, for memory growth on the bot's 640 MiB cap.
  soak: {
    executor: "constant-arrival-rate",
    rate: peak(5),
    duration: main("1h"),
    ...VUS,
  },
};

const SECONDS_PER_UNIT = { ms: 0.001, s: 1, m: 60, h: 3600 };

function seconds(duration) {
  let total = 0;
  for (const [, amount, unit] of duration.matchAll(/(\d+)(ms|s|m|h)/g)) {
    total += Number(amount) * SECONDS_PER_UNIT[unit];
  }
  return total;
}

export function publishSeconds(scenario) {
  const durations = scenario.stages
    ? scenario.stages.map((stage) => stage.duration)
    : [scenario.duration];
  return durations.map(seconds).reduce((sum, value) => sum + value, 0);
}
