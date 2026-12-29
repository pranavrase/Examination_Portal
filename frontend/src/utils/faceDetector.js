import wasmLoaderPath from '@mediapipe/tasks-vision/wasm/vision_wasm_internal.js?url';
import wasmBinaryPath from '@mediapipe/tasks-vision/wasm/vision_wasm_internal.wasm?url';

let detectorPromise = null;

/** Load Google's MediaPipe face detector once. Its files are served by this site; video never leaves the browser. */
export const loadFaceDetector = () => {
  if (!detectorPromise) {
    detectorPromise = import('@mediapipe/tasks-vision')
      .then(({ FaceDetector }) =>
        FaceDetector.createFromOptions(
          { wasmLoaderPath, wasmBinaryPath },
          {
            baseOptions: { modelAssetPath: '/models/blaze_face_short_range.tflite' },
            runningMode: 'VIDEO',
            minDetectionConfidence: 0.5,
          }
        )
      )
      .catch((err) => {
        detectorPromise = null; // allow another try
        throw err;
      });
  }
  return detectorPromise;
};

/** Number of faces in the current video frame. */
export const countFaces = (detector, video) =>
  detector.detectForVideo(video, performance.now()).detections.length;

export const isCameraLive = (stream) => {
  const track = stream?.getVideoTracks()[0];
  return Boolean(track && track.readyState === 'live' && track.enabled && !track.muted);
};

/** Small JPEG of the current frame as base64, or null when there is no picture. */
export const takePhoto = (video) => {
  if (!video?.videoWidth) return null;
  const canvas = document.createElement('canvas');
  canvas.width = 320;
  canvas.height = Math.round((320 * video.videoHeight) / video.videoWidth);
  canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', 0.6).split(',')[1] || null;
};
