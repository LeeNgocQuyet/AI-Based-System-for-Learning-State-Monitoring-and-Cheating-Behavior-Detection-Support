const _aiHost = (typeof window !== 'undefined' && window.location && window.location.hostname === '127.0.0.1')
  ? '127.0.0.1'
  : 'localhost';
const AI_BASE_URL = (typeof window !== 'undefined' && window.EDUFOCUS_AI_BASE_URL)
  || `http://${_aiHost}:8010`;

function makeAiHttpError(response, payload) {
  const err = new Error((payload && payload.detail) || `AI HTTP ${response.status}`);
  err.status = response.status;
  return err;
}

export async function startAiSession(sessionId, accessToken) {
  const response = await fetch(`${AI_BASE_URL}/sessions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, access_token: accessToken }),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw makeAiHttpError(response, payload);
  return payload;
}

export async function sendAiFrame(aiSessionId, jpegBlob) {
  const response = await fetch(`${AI_BASE_URL}/frames/${encodeURIComponent(aiSessionId)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'image/jpeg' },
    body: jpegBlob,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw makeAiHttpError(response, payload);
  return payload;
}

export async function stopAiSession(aiSessionId) {
  if (!aiSessionId) return;
  try {
    await fetch(`${AI_BASE_URL}/sessions/${encodeURIComponent(aiSessionId)}`, {
      method: 'DELETE',
    });
  } catch (e) {}
}
