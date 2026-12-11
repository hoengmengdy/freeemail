/**
 * Cloudflare Email Worker -> MailBox Hub webhook.
 *
 * Setup:
 *   1. Cloudflare dashboard -> your domain -> Email -> Email Routing -> Enable.
 *      Cloudflare adds the MX records (route1/2/3.mx.cloudflare.net) for you.
 *   2. Workers & Pages -> Create Worker -> paste this file -> Deploy.
 *   3. Worker -> Settings -> Variables:
 *        WEBHOOK_URL    = https://YOUR_APP_DOMAIN/api/webhooks/inbound/cloudflare
 *        WEBHOOK_SECRET = (secret) same value as CLOUDFLARE_WEBHOOK_SECRET in .env
 *   4. Email Routing -> Routing rules -> Catch-all address -> Action "Send to a Worker" -> this worker.
 *
 * Signature: hex(HMAC-SHA256(secret, `${timestamp}.${sha256hex(rawBody)}`))
 */
export default {
  async email(message, env) {
    const raw = new Uint8Array(await new Response(message.raw).arrayBuffer());
    const timestamp = Math.floor(Date.now() / 1000).toString();

    const bodyHash = toHex(await crypto.subtle.digest("SHA-256", raw));
    const key = await crypto.subtle.importKey(
      "raw",
      new TextEncoder().encode(env.WEBHOOK_SECRET),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["sign"],
    );
    const signature = toHex(
      await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(`${timestamp}.${bodyHash}`)),
    );

    const res = await fetch(env.WEBHOOK_URL, {
      method: "POST",
      headers: {
        "Content-Type": "message/rfc822",
        "X-MailboxHub-Timestamp": timestamp,
        "X-MailboxHub-Signature": signature,
        "X-MailboxHub-Recipient": message.to,
        "X-MailboxHub-Sender": message.from,
      },
      body: raw,
    });

    if (res.status === 406) {
      // No such mailbox: bounce instead of silently dropping.
      message.setReject("Unknown recipient");
    } else if (!res.ok) {
      // Throwing makes Cloudflare report a temporary failure so the sender retries.
      throw new Error(`MailBox Hub webhook failed: ${res.status}`);
    }
  },
};

function toHex(buffer) {
  return [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
