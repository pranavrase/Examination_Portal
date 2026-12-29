import { useEffect, useRef, useState } from 'react';
import axiosInstance from '../api/axiosInstance';
import { countFaces, isCameraLive, loadFaceDetector, takePhoto } from '../utils/faceDetector';

const CHECK_EVERY_MS = 1000;
const SEND_EVERY_MS = 10000;
const FIRST_WARNING_AFTER_MS = 5000;
const NEXT_WARNING_AFTER_MS = 15000;
// One stray detection or a missed frame should not change what the examiner sees
const MULTIPLE_FACES_AFTER_MS = 2000;

/**
 * Watches the student's camera during an exam. The server counts the warnings and
 * submits the exam at the limit; this hook only reports what the camera shows.
 *
 * @param {Object} options
 * @param {React.RefObject<HTMLVideoElement>} options.videoRef - video element playing the stream
 * @param {MediaStream|null} options.stream
 * @param {number|null} options.attemptId
 * @param {boolean} options.enabled
 * @param {Function} options.onEnded - called once when the server has ended the exam
 */
export const useCameraMonitor = ({ videoRef, stream, attemptId, enabled, onEnded }) => {
  const [state, setState] = useState('ok'); // 'ok' | 'no_face' | 'multiple_faces' | 'camera_off'
  const [warnings, setWarnings] = useState(0);
  const [maxWarnings, setMaxWarnings] = useState(3);
  const onEndedRef = useRef(onEnded);
  onEndedRef.current = onEnded;

  useEffect(() => {
    if (!enabled || !stream || !attemptId) return undefined;

    let stopped = false;
    let sending = false;
    let detector = null;
    let missingSince = null;
    let severalSince = null;
    let nextWarningAt = null;
    let lastSentAt = 0;
    let lastSentState = null;

    const send = async (currentState, warning) => {
      if (sending) return;
      sending = true;
      try {
        const { data } = await axiosInstance.post(`/exam-attempts/${attemptId}/camera`, {
          state: currentState,
          photo: currentState === 'camera_off' ? null : takePhoto(videoRef.current),
          warning,
        });
        if (stopped) return;
        lastSentAt = Date.now();
        lastSentState = currentState;
        if (warning) nextWarningAt = Date.now() + NEXT_WARNING_AFTER_MS;
        setWarnings(data.warnings);
        setMaxWarnings(data.max_warnings);
        if (data.ended || !data.required) {
          stopped = true;
          clearInterval(timer);
          if (data.ended) onEndedRef.current?.(data);
        }
      } catch (err) {
        // Keep watching; the next check tries again
        console.warn('Camera update was not sent:', err?.message);
      } finally {
        sending = false;
      }
    };

    const check = () => {
      if (stopped) return;
      const video = videoRef.current;
      const now = Date.now();
      let seen = 'ok';

      if (!isCameraLive(stream)) {
        seen = 'camera_off';
      } else if (!detector || !video || video.readyState < 2) {
        return; // still starting
      } else {
        const faces = countFaces(detector, video);
        if (faces === 0) seen = 'no_face';
        else if (faces > 1) seen = 'multiple_faces';
      }

      if (seen === 'no_face' || seen === 'camera_off') {
        if (missingSince === null) {
          missingSince = now;
          nextWarningAt = now + FIRST_WARNING_AFTER_MS;
        }
      } else {
        missingSince = null;
        nextWarningAt = null;
      }
      severalSince = seen === 'multiple_faces' ? severalSince ?? now : null;

      const shown =
        seen === 'multiple_faces' && now - severalSince < MULTIPLE_FACES_AFTER_MS ? 'ok' : seen;
      setState(shown);

      const warning = nextWarningAt !== null && now >= nextWarningAt;
      const alert = shown === 'multiple_faces' && lastSentState !== shown;
      if (warning || alert || now - lastSentAt >= SEND_EVERY_MS) send(shown, warning);
    };

    const timer = setInterval(check, CHECK_EVERY_MS);
    loadFaceDetector()
      .then((loaded) => {
        detector = loaded;
      })
      .catch((err) => console.error('Face detector failed to load:', err));

    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [enabled, stream, attemptId, videoRef]);

  return { state, warnings, maxWarnings };
};

export default useCameraMonitor;
