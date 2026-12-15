/**
 * EduFocus — WebRTC Camera Management
 */

let _currentStream = null;
let _persistentVideo = null;

function getPersistentVideo() {
  if (_persistentVideo) return _persistentVideo;
  _persistentVideo = document.createElement('video');
  _persistentVideo.muted = true;
  _persistentVideo.playsInline = true;
  _persistentVideo.autoplay = true;
  _persistentVideo.style.display = 'none';
  document.body.appendChild(_persistentVideo);
  return _persistentVideo;
}

/**
 * Request camera access using getUserMedia.
 * @returns {Promise<MediaStream>}
 */
export async function requestCamera() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new CameraError('unsupported', 'Trình duyệt không hỗ trợ webcam.');
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
      audio: false
    });
    _currentStream = stream;
    const persistentVideo = getPersistentVideo();
    persistentVideo.srcObject = stream;
    persistentVideo.play().catch(() => {});
    return stream;
  } catch (err) {
    if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
      throw new CameraError('denied', 'Bạn đã từ chối quyền truy cập camera.');
    }
    if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
      throw new CameraError('unavailable', 'Không tìm thấy camera trên thiết bị.');
    }
    if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
      throw new CameraError('unavailable', 'Camera đang được sử dụng bởi ứng dụng khác.');
    }
    throw new CameraError('unavailable', err.message || 'Không thể truy cập camera.');
  }
}

/**
 * Attach a MediaStream to a <video> element.
 * @param {MediaStream} stream
 * @param {HTMLVideoElement} videoElement
 */
export function attachToVideo(stream, videoElement) {
  if (!videoElement) return;
  videoElement.srcObject = stream;
  videoElement.muted = true;
  videoElement.playsInline = true;
  videoElement.autoplay = true;
  videoElement.play().catch(() => {});
  const persistentVideo = getPersistentVideo();
  persistentVideo.srcObject = stream;
  persistentVideo.play().catch(() => {});
}

/**
 * Stop all tracks in a stream.
 * @param {MediaStream} stream
 */
export function stopCamera(stream) {
  if (!stream) return;
  stream.getTracks().forEach(track => track.stop());
  if (stream === _currentStream) _currentStream = null;
}

/**
 * Stop the currently held stream.
 */
export function stopCurrentCamera() {
  stopCamera(_currentStream);
}

export function getCurrentCameraStream() {
  return _currentStream && _currentStream.active ? _currentStream : null;
}

/**
 * Get the current camera status.
 * @returns {'ready'|'idle'}
 */
export function getCameraStatus() {
  if (_currentStream && _currentStream.active) return 'ready';
  return 'idle';
}

/**
 * Capture the current webcam frame as a JPEG for event evidence.
 * @param {HTMLVideoElement} videoElement
 * @returns {Promise<Blob>}
 */
export async function captureVideoFrame(videoElement) {
  if (!videoElement || !videoElement.videoWidth || !videoElement.videoHeight) {
    throw new Error('Camera frame is not ready');
  }

  const maxWidth = 960;
  const scale = Math.min(1, maxWidth / videoElement.videoWidth);
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(videoElement.videoWidth * scale);
  canvas.height = Math.round(videoElement.videoHeight * scale);
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Cannot create evidence canvas');

  context.drawImage(videoElement, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      blob => blob ? resolve(blob) : reject(new Error('Cannot encode evidence image')),
      'image/jpeg',
      0.82,
    );
  });
}

// Custom error class for camera errors
export class CameraError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code; // 'denied' | 'unavailable' | 'unsupported' | 'idle'
    this.name = 'CameraError';
  }
}
