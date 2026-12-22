// Load test of the broker command path (docs/load-testing.md). The publish scenario
// sends CommandData envelopes as the gateway does; the collect scenario drains the
// replies and times each one against the publish timestamp carried in its id.
import { fail, sleep } from "k6";
import exec from "k6/execution";
import { Counter, Rate, Trend } from "k6/metrics";
import k9amqp from "k6/x/k9amqp";
import queue from "k6/x/k9amqp/queue";
import { SCENARIOS, publishSeconds } from "./scenarios.js";

// The topology the core declares at startup (bot/data/broker_topology.py).
const COMMANDS_EXCHANGE = "resenhazord.commands";
const WHATSAPP_COMMAND_KEY = "command.whatsapp";
const COMMANDS_QUEUE = "commands.quorum";
const EVENTS_EXCHANGE = "resenhazord.events";
const WHATSAPP_REPLY_KEY = "reply.whatsapp";
const GATEWAY_REPLIES_QUEUE = "replies.quorum";
// k6 takes the gateway's place with a classic queue of its own: a basic.get on a quorum
// queue takes about 2 ms, too slow for one collector to keep up with the bot.
const REPLIES_QUEUE = "load.replies";
const PERSISTENT = 2;

// Commands that run on local state alone: no external API, no WhatsApp call.
const COMMANDS = [
  ",d20",
  ",menu",
  ",oi",
  ",mateus",
  ",jackpot",
  ",lua",
  ",borges",
];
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
// After the last publish, the collector waits this long without a reply before it
// counts whatever is still missing as lost, and never longer than the drain cap.
const IDLE_MS = 10000;
const DRAIN_MS = 120000;
const POLL_SECONDS = 0.002;
const READY_ATTEMPTS = 120;

const AMQP = { host: "rabbitmq", port: 5672 };
const POOL = { channels_per_conn: 10, channels_cache_size: 100 };
const client = new k9amqp.Client(AMQP, POOL);
const utf8 = new TextDecoder();

const roundTrip = new Trend("round_trip", true);
const commandErrors = new Rate("command_errors");
const commandsPublished = new Counter("commands_published");
const repliesReceived = new Counter("replies_received");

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
  tags: { testid: TESTID, load_scenario: SCENARIO },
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
      text: COMMANDS[seq % COMMANDS.length],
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

function failed(body) {
  if (body.length > SHORT_REPLY_BYTES) return false;
  // The extension hands the body over as an array of bytes.
  const reply = JSON.parse(utf8.decode(new Uint8Array(body)));
  const messages = reply.messages;
  if (messages.length === 0) return true;
  return messages.some((message) => message.content.text === UNEXPECTED_ERROR);
}

function record(delivery, seen) {
  // The core publishes each reply with the envelope id as its correlation id.
  const [seq, sentAt] = delivery.correlation_id.split(":").map(Number);
  seen.add(seq);
  roundTrip.add(Date.now() - sentAt);
  commandErrors.add(failed(delivery.body));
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

export function teardown() {
  client.teardown();
}
