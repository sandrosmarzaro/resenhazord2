// Thrown by a message handler that can't run yet: the broker adapter leaves the message
// unsettled, so it goes back to the queue when the channel closes. The gateway closes it
// on every WhatsApp reconnect (WhatsAppSession.cleanup), so the message waits for the next
// socket instead of being dead-lettered.
export default class DeliveryDeferredError extends Error {}
