// A group change the core reacts to; `action` picks the routing key group.<action>.
export interface GroupEvent {
  id: string;
  action: string;
  participants?: unknown[];
}
