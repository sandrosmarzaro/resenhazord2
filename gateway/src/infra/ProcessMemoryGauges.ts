import type { Meter } from '@opentelemetry/api';

type MemoryField = keyof NodeJS.MemoryUsage;

// The edge VM swap-thrashes every few days and the gateway is the only process on it that
// grows (#393). RSS says how big it is; heap, external and ArrayBuffers say whether JS
// objects or Buffers hold it, or whether it lives outside all of them (native).
// RSS matches the core bot's metric name.
export default class ProcessMemoryGauges {
  private static readonly GAUGES: Record<MemoryField, { name: string; description: string }> = {
    rss: { name: 'process.memory.rss', description: 'Resident memory of the gateway process' },
    heapTotal: { name: 'process.memory.heap_total', description: 'JavaScript heap reserved' },
    heapUsed: { name: 'process.memory.heap_used', description: 'JavaScript heap in use' },
    external: {
      name: 'process.memory.external',
      description: 'Memory held outside the JavaScript heap, Buffers included',
    },
    arrayBuffers: {
      name: 'process.memory.array_buffers',
      description: 'Memory held by ArrayBuffers and Buffers',
    },
  };

  static register(meter: Meter): void {
    const gauges = Object.entries(this.GAUGES).map(([field, { name, description }]) => ({
      field: field as MemoryField, // Object.entries widens keys to string
      gauge: meter.createObservableGauge(name, { unit: 'By', description }),
    }));
    meter.addBatchObservableCallback(
      (result) => {
        const usage = process.memoryUsage();
        gauges.forEach(({ field, gauge }) => result.observe(gauge, usage[field]));
      },
      gauges.map(({ gauge }) => gauge),
    );
  }
}
