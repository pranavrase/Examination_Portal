import React, { useEffect, useRef, useState } from 'react';
import { countFaces, isCameraLive, loadFaceDetector } from '../../utils/faceDetector';

const CAMERA_ERRORS = {
  NotAllowedError: 'Camera access is blocked. Click the camera or lock icon beside the web address, allow the camera, then try again. On Windows, also check Settings > Privacy & security > Camera.',
  NotFoundError: 'No camera was found. Connect one and try again.',
  NotReadableError: 'Another app is using your camera. Close it and try again.',
};

/**
 * Shown before an exam that needs a camera: the student agrees to monitoring, turns the
 * camera on, and can start once exactly one face is visible.
 *
 * @param {Object} props
 * @param {string} props.examTitle
 * @param {boolean} props.isResuming - the student is returning to an exam already in progress
 * @param {Function} props.onReady - receives the camera MediaStream
 * @param {Function} props.onCancel
 */
const CameraCheck = ({ examTitle, isResuming, onReady, onCancel }) => {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const handedOverRef = useRef(false);
  const [agreed, setAgreed] = useState(false);
  const [stream, setStream] = useState(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState(null);
  const [faces, setFaces] = useState(null); // null while the detector is loading

  // Turn the camera off if the student leaves without starting
  useEffect(
    () => () => {
      if (!handedOverRef.current) streamRef.current?.getTracks().forEach((track) => track.stop());
    },
    []
  );

  const turnOnCamera = async () => {
    setError(null);
    setStarting(true);
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error('This browser cannot use the camera here. Open the site over https in a recent browser.');
      }
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false,
      });
      streamRef.current = media;
      setStream(media);
    } catch (err) {
      setError(CAMERA_ERRORS[err.name] || err.message || 'The camera could not be started.');
    } finally {
      setStarting(false);
    }
  };

  useEffect(() => {
    if (!stream) return undefined;
    let cancelled = false;
    let timer;
    videoRef.current.srcObject = stream;
    loadFaceDetector()
      .then((detector) => {
        if (cancelled) return;
        timer = setInterval(() => {
          const video = videoRef.current;
          if (!isCameraLive(stream)) setFaces(0);
          else if (video?.readyState >= 2) setFaces(countFaces(detector, video));
        }, 500);
      })
      .catch(() => {
        if (!cancelled) setError('The face check could not be loaded. Check your connection and refresh the page.');
      });
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [stream]);

  const start = () => {
    handedOverRef.current = true;
    onReady(stream);
  };

  const status =
    faces === null
      ? { color: 'secondary', icon: 'bi-hourglass-split', text: 'Loading the face check...' }
      : faces === 0
      ? { color: 'warning', icon: 'bi-person-x', text: "We can't see your face. Face the camera in good light." }
      : faces > 1
      ? { color: 'warning', icon: 'bi-people', text: 'More than one face is visible. You must be alone.' }
      : { color: 'success', icon: 'bi-check-circle-fill', text: 'Your face is visible. You can start.' };

  return (
    <div className="min-vh-100 bg-dark text-white d-flex align-items-center justify-content-center p-3" id="camera-check">
      <div className="card bg-black text-white border-secondary border-opacity-50 rounded-4 shadow-lg w-100" style={{ maxWidth: 560 }}>
        <div className="card-body p-4">
          <h4 className="fw-bold mb-1">
            <i className="bi bi-camera-video-fill text-primary me-2" />
            Camera check
          </h4>
          <p className="text-white-50 small mb-3">{examTitle}.{' '}
            {isResuming
              ? 'Your exam timer is still running. Turn your camera on to continue.'
              : 'The exam timer starts after this step.'}
          </p>

          <div
            className="bg-dark rounded-3 overflow-hidden mb-3 d-flex align-items-center justify-content-center"
            style={{ aspectRatio: '4 / 3' }}
          >
            {stream ? (
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className="w-100 h-100"
                style={{ objectFit: 'cover', transform: 'scaleX(-1)' }}
              />
            ) : (
              <i className="bi bi-camera-video-off display-3 text-secondary" />
            )}
          </div>

          {error && (
            <div className="alert alert-danger py-2 small" role="alert">
              {error}
            </div>
          )}

          {stream ? (
            <div className={`text-${status.color} fw-semibold small mb-3`} role="status">
              <i className={`bi ${status.icon} me-2`} />
              {status.text}
            </div>
          ) : (
            <>
              <ul className="small text-white ps-3 mb-3">
                <li>Your camera stays on until you submit. No sound is recorded.</li>
                <li>Your examiner and the admins can see a photo of you about every 10 seconds.</li>
                <li>
                  If your face isn't visible for 5 seconds you get a warning. The <strong>3rd warning submits your exam</strong>.
                </li>
                <li>A photo is saved with each warning, or if several faces are seen, and deleted after 30 days.</li>
              </ul>
              <div className="form-check mb-3">
                <input
                  className="form-check-input"
                  type="checkbox"
                  id="camera-consent"
                  checked={agreed}
                  onChange={(e) => setAgreed(e.target.checked)}
                />
                <label className="form-check-label small" htmlFor="camera-consent">
                  I agree to camera monitoring during this exam.
                </label>
              </div>
            </>
          )}

          <div className="d-flex justify-content-between gap-2">
            <button type="button" className="btn btn-outline-light rounded-3" onClick={onCancel}>
              Cancel
            </button>
            {stream ? (
              <button
                type="button"
                id="btn-start-camera-exam"
                className="btn btn-success rounded-3 fw-semibold"
                disabled={faces !== 1}
                onClick={start}
              >
                {isResuming ? 'Continue Exam' : 'Start Exam'}
              </button>
            ) : (
              <button
                type="button"
                id="btn-turn-on-camera"
                className="btn btn-primary rounded-3 fw-semibold"
                disabled={!agreed || starting}
                onClick={turnOnCamera}
              >
                {starting ? 'Starting camera...' : 'Turn On Camera'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default CameraCheck;
