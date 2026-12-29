import React, { useEffect, useRef } from 'react';
import { useCameraMonitor } from '../../hooks/useCameraMonitor';

const PROBLEMS = {
  no_face: "We can't see your face. Return to the camera now.",
  camera_off: 'Your camera is off. Reconnect it and refresh this page now.',
};

/** The student's own camera in the corner of the exam, with the no-face warnings. */
const CameraPreview = ({ stream, attemptId, enabled, onEnded }) => {
  const videoRef = useRef(null);
  const { state, warnings, maxWarnings } = useCameraMonitor({ videoRef, stream, attemptId, enabled, onEnded });
  const problem = PROBLEMS[state];

  useEffect(() => {
    videoRef.current.srcObject = stream;
  }, [stream]);

  return (
    <>
      {problem && (
        <div
          className="position-fixed top-0 start-50 translate-middle-x mt-2 px-4 py-3 bg-danger text-white rounded-3 shadow-lg text-center"
          style={{ zIndex: 1080, maxWidth: '92vw' }}
          role="alert"
          id="camera-warning"
        >
          <div className="fw-bold">
            <i className="bi bi-exclamation-triangle-fill me-2" />
            {problem}
          </div>
          <div className="small">
            Camera warnings: {warnings} of {maxWarnings}. Your exam is submitted at {maxWarnings}.
          </div>
        </div>
      )}

      <div
        className={`position-fixed rounded-3 overflow-hidden shadow border border-2 bg-black ${
          problem ? 'border-danger' : state === 'multiple_faces' ? 'border-warning' : 'border-success'
        }`}
        style={{ right: 16, bottom: 88, width: 'clamp(120px, 14vw, 170px)', zIndex: 1040, pointerEvents: 'none' }}
        id="camera-preview"
      >
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          className="d-block w-100"
          style={{ aspectRatio: '4 / 3', objectFit: 'cover', transform: 'scaleX(-1)' }}
        />
        <div className="text-white text-center py-1" style={{ fontSize: '0.72rem' }}>
          <i className="bi bi-record-circle-fill text-danger me-1" />
          {state === 'multiple_faces' ? 'More than one face' : `Camera warnings: ${warnings}/${maxWarnings}`}
        </div>
      </div>
    </>
  );
};

export default CameraPreview;
