// Load test of the broker command path (docs/load-testing.md). The publish scenario
// sends CommandData envelopes as the gateway does; the collect scenario drains the
// replies and times each one against the publish timestamp carried in its id.
import { fail, sleep } from "k6";
import exec from "k6/execution";
import http from "k6/http";
import { Counter, Gauge, Rate, Trend } from "k6/metrics";
import k9amqp from "k6/x/k9amqp";
import queue from "k6/x/k9amqp/queue";
import { MIXES } from "./mixes.js";
import { SCENARIOS, publishSeconds } from "./scenarios.js";

// The topology the core declares at startup (bot/data/platform/broker_topology.py).
const COMMANDS_EXCHANGE = "resenhazord.commands";
const WHATSAPP_COMMAND_KEY = "command.whatsapp";
const COMMANDS_QUEUE = "commands.quorum";
const EVENTS_EXCHANGE = "resenhazord.events";
const WHATSAPP_REPLY_KEY = "reply.whatsapp";
const GATEWAY_REPLIES_QUEUE = "replies.quorum";
// k6 takes the gateway's place with a classic queue of its own: a basic.get on a quorum
// queue takes about 2 ms, too slow for one collector to keep up with the bot.
const REPLIES_QUEUE = "load.replies";
const DEAD_LETTER_QUEUE = "commands.dlq";
const PERSISTENT = 2;

const MIX = __ENV.LOAD_MIX || "pure";
const COMMANDS = MIXES[MIX];
const GROUPS = 20;
const SENDERS = 50;
const UNEXPECTED_ERROR = "Ocorreu um erro ao executar o comando.";
// An error or empty reply takes about 250 bytes. Anything longer is a real answer, and
// reading a body byte by byte through the extension would slow the collector down.
const SHORT_REPLY_BYTES = 512;

const SCENARIO = __ENV.LOAD_SCENARIO;
const TESTID = __ENV.LOAD_TESTID;
const PROFILE = SCENARIOS[SCENARIO];
const PUBLISH_MS = publishSeconds(PROFILE) * 1000;
// The retry ladder holds a failing command 5s, 30s and 2m (bot/data/platform/broker_topology.py).
const LADDER_MS = 155000;
// After the last publish, the collector waits this long without a reply before it
// counts whatever is still missing as lost, and never longer than the drain cap. An
// error-injection run waits out the whole ladder.
const IDLE_MS = SCENARIO === "errors" ? LADDER_MS + 10000 : 10000;
const DRAIN_MS = Math.max(120000, IDLE_MS + 30000);
const POLL_SECONDS = 0.002;
const READY_ATTEMPTS = 120;

const AMQP = { host: "rabbitmq", port: 5672 };
const POOL = { channels_per_conn: 10, channels_cache_size: 100 };
const client = new k9amqp.Client(AMQP, POOL);
const utf8 = new TextDecoder();

// The core's own metrics, read from the local OTel collector once the run ends.
const COLLECTOR_METRICS = "http://otel-collector:8889/metrics";
const LANE_WAIT = "command_lane_wait_milliseconds";
const LANE_WAIT_QUANTILE = 0.95;

const roundTrip = new Trend("round_trip", true);
// ,dl apart: the latency SLO leaves it out.
const dlRoundTrip = new Trend("dl_round_trip", true);
const commandErrors = new Rate("command_errors");
const commandsPublished = new Counter("commands_published");
const repliesReceived = new Counter("replies_received");
const laneWaitAverage = new Gauge("lane_wait_avg", true);
const laneWaitP95 = new Gauge("lane_wait_p95", true);
const coreRetries = new Gauge("core_retries");
const coreDeadLetters = new Gauge("core_dead_letters");
const deadLetterDepth = new Gauge("dlq_depth");

export const options = {
  scenarios: {
    publish: { ...PROFILE, exec: "publish" },
    collect: {
      executor: "per-vu-iterations",
      vus: 1,
      iterations: 1,
      maxDuration: `${Math.ceil((PUBLISH_MS + DRAIN_MS) / 1000) + 30}s`,
      exec: "collect",
    },
  },
  tags: { testid: TESTID, load_scenario: SCENARIO, load_mix: MIX },
  // The SLOs behind the burn-rate alerts: 95% of runs succeed, 90% finish under 10s.
  // p95 and p99 under the same 10s keep a margin over the latency target.
  thresholds: {
    round_trip: ["p(95)<10000", "p(99)<10000"],
    command_errors: ["rate<0.05"],
  },
  summaryTrendStats: ["avg", "med", "p(90)", "p(95)", "p(99)", "max"],
};

export function setup() {
  // The core declares the topology once its broker link is up, which can trail /health.
  for (let attempt = 0; attempt < READY_ATTEMPTS; attempt++) {
    if (consumers(COMMANDS_QUEUE) > 0) return routeReplies();
    sleep(1);
  }
  fail(`nothing consumes ${COMMANDS_QUEUE}`);
}

function routeReplies() {
  const binding = { key: WHATSAPP_REPLY_KEY, exchange: EVENTS_EXCHANGE };
  queue.declare(client, { name: REPLIES_QUEUE });
  queue.bind(client, { name: REPLIES_QUEUE, ...binding });
  // No gateway drains the quorum queue here, so it would only pile up.
  queue.unbind(client, { name: GATEWAY_REPLIES_QUEUE, ...binding });
}

function consumers(name) {
  try {
    return queue.declare(client, { name, passive: true }).consumers;
  } catch {
    return 0;
  }
}

function chat(seq) {
  // A spike is one group flooding; the rest spread over several groups.
  const group = SCENARIO === "spike" ? 0 : seq % GROUPS;
  const sender = seq % SENDERS;
  return {
    jid: `1200000000000000${String(group).padStart(2, "0")}@g.us`,
    sender: `55279000000${String(sender).padStart(2, "0")}@s.whatsapp.net`,
  };
}

export function publish() {
  const seq = exec.scenario.iterationInTest;
  const { jid, sender } = chat(seq);
  const envelope = {
    id: `${seq}:${Date.now()}`,
    data: {
      text: COMMANDS[seq % COMMANDS.length].text,
      jid,
      sender_jid: sender,
      participant: sender,
      is_group: true,
      mentioned_jids: [],
      // Unique per run and iteration, or the Redis inbox drops it as a redelivery.
      message_id: `${TESTID}-${seq}`,
      push_name: "k6",
    },
  };
  // A failed publish throws, and the collector counts the command as lost.
  client.publish(
    { exchange: COMMANDS_EXCHANGE, key: WHATSAPP_COMMAND_KEY },
    {
      content_type: "application/json",
      delivery_mode: PERSISTENT,
      body: JSON.stringify(envelope),
    },
  );
  commandsPublished.add(1);
}

function failed(body, command) {
  if (body.length > SHORT_REPLY_BYTES) return false;
  // The extension hands the body over as an array of bytes.
  const reply = JSON.parse(utf8.decode(new Uint8Array(body)));
  const messages = reply.messages;
  if (messages.length === 0) return true;
  if (messages.some((message) => message.content.text === UNEXPECTED_ERROR)) return true;
  return command.expect !== undefined && messages[0].content.type !== command.expect;
}

function record(delivery, seen) {
  // The core publishes each reply with the envelope id as its correlation id.
  const [seq, sentAt] = delivery.correlation_id.split(":").map(Number);
  const command = COMMANDS[seq % COMMANDS.length];
  seen.add(seq);
  (command.dl ? dlRoundTrip : roundTrip).add(Date.now() - sentAt);
  commandErrors.add(failed(delivery.body, command));
  repliesReceived.add(1);
}

function drain() {
  const publishEnd = Date.now() + PUBLISH_MS;
  const seen = new Set();
  let lastReply = Date.now();
  while (Date.now() < publishEnd + DRAIN_MS) {
    const response = client.get({ queue: REPLIES_QUEUE, auto_ack: true });
    if (response.ok) {
      record(response.delivery, seen);
      lastReply = Date.now();
      continue;
    }
    if (Date.now() > publishEnd && Date.now() - lastReply > IDLE_MS) break;
    sleep(POLL_SECONDS);
  }
  // Every publish has ended by now, and this iteration is the only one still running.
  // A command without a reply was dropped by the queue cap, dead-lettered, or still
  // stuck when the drain gave up.
  const lost = exec.instance.iterationsCompleted - seen.size;
  for (let i = 0; i < lost; i++) commandErrors.add(true);
}

export function collect() {
  try {
    drain();
  } catch (error) {
    // The replies read so far could still pass the thresholds.
    exec.test.fail(`the collector stopped: ${error}`);
  }
}

// The value under which a share of a Prometheus histogram's observations fall,
// interpolated inside the bucket that holds it.
function histogramQuantile(buckets, quantile) {
  const total = buckets[buckets.length - 1].count;
  const rank = total * quantile;
  let previous = { le: 0, count: 0 };
  for (const bucket of buckets) {
    if (bucket.count >= rank) {
      if (!Number.isFinite(bucket.le)) return previous.le;
      const share = (rank - previous.count) / (bucket.count - previous.count || 1);
      return previous.le + (bucket.le - previous.le) * share;
    }
    previous = bucket;
  }
  return previous.le;
}

function sampleSum(text, name) {
  const pattern = new RegExp(`^${name}(?:\\{[^}]*\\})? (\\S+)$`, "gm");
  return [...text.matchAll(pattern)].reduce((sum, match) => sum + Number(match[1]), 0);
}

function laneWaitBuckets(text) {
  const totals = new Map();
  const pattern = new RegExp(`^${LANE_WAIT}_bucket\\{[^}]*le="([^"]+)"[^}]*\\} (\\S+)$`, "gm");
  for (const [, le, count] of text.matchAll(pattern)) {
    const bound = le === "+Inf" ? Infinity : Number(le);
    totals.set(bound, (totals.get(bound) || 0) + Number(count));
  }
  return [...totals].map(([le, count]) => ({ le, count })).sort((a, b) => a.le - b.le);
}

function recordCoreMetrics() {
  const response = http.get(COLLECTOR_METRICS);
  if (response.status !== 200) {
    console.warn(`no core metrics from the collector: ${response.status}`);
    return;
  }
  const text = response.body;
  const waits = sampleSum(text, `${LANE_WAIT}_count`);
  if (waits > 0) {
    laneWaitAverage.add(sampleSum(text, `${LANE_WAIT}_sum`) / waits);
    laneWaitP95.add(histogramQuantile(laneWaitBuckets(text), LANE_WAIT_QUANTILE));
  }
  coreRetries.add(sampleSum(text, "command_retries_total"));
  coreDeadLetters.add(sampleSum(text, "command_dlq_total"));
}

export function teardown() {
  // Long enough for the core's 5s metric export to carry the last commands.
  sleep(6);
  recordCoreMetrics();
  deadLetterDepth.add(queue.declare(client, { name: DEAD_LETTER_QUEUE, passive: true }).messages);
  client.teardown();
}
