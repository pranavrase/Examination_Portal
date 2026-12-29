import React, { useState } from 'react';
import { getCameraAlerts } from '../../api/examinerApi';
import { useAuth } from '../../context/AuthContext';

const STATES = {
  ok: { label: 'Face visible', color: 'success' },
  no_face: { label: 'No face', color: 'danger' },
  multiple_faces: { label: 'More than one face', color: 'warning' },
  camera_off: { label: 'Camera off', color: 'danger' },
  offline: { label: 'No signal', color: 'secondary' },
  ended: { label: 'Finished', color: 'secondary' },
};

const ALERT_LABELS = {
  no_face: 'No face',
  camera_off: 'Camera off',
  multiple_faces: 'More than one face',
};

const Photo = ({ src, name }) =>
  src ? (
    <img src={src} alt={`Camera of ${name}`} className="w-100 d-block" style={{ aspectRatio: '4 / 3', objectFit: 'cover' }} />
  ) : (
    <div className="d-flex align-items-center justify-content-center bg-dark text-secondary" style={{ aspectRatio: '4 / 3' }}>
      <i className="bi bi-camera-video-off fs-2" />
    </div>
  );

/** Latest camera photo of each student in exams that need a camera, with their saved alerts. */
const CameraFeed = ({ sessions }) => {
  const { role } = useAuth();
  const [openSession, setOpenSession] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [alertsStatus, setAlertsStatus] = useState('idle'); // 'loading' | 'ready' | 'error'

  // Students still in the exam, and finished ones only if something was recorded
  const cameras = sessions.filter((s) => s.camera && (s.camera.state !== 'ended' || s.camera.alert_count > 0));
  if (cameras.length === 0) return null;

  const showAlerts = async (session) => {
    setOpenSession(session);
    setAlerts([]);
    setAlertsStatus('loading');
    try {
      setAlerts(await getCameraAlerts(session.id));
      setAlertsStatus('ready');
    } catch (err) {
      setAlertsStatus('error');
    }
  };

  return (
    <div className="px-4 pb-4" id="camera-feed">
      <h6 className="fw-bold text-dark mb-3">
        <i className="bi bi-camera-video-fill text-primary me-2" />
        Student cameras
      </h6>
      <div className="row g-3">
        {cameras.map((s) => {
          const state = STATES[s.camera.state] || STATES.offline;
          return (
            <div key={s.id} className="col-6 col-md-4 col-xl-3">
              <div className={`border border-2 border-${state.color} rounded-3 overflow-hidden h-100`}>
                <Photo src={s.camera.photo} name={s.candidate_name} />
                <div className="p-2">
                  <div className="fw-semibold text-dark small text-truncate">{s.candidate_name}</div>
                  <div className="text-muted text-truncate" style={{ fontSize: '0.72rem' }}>{s.exam_title}</div>
                  <div className="d-flex flex-wrap justify-content-between align-items-center gap-1 mt-1">
                    <span className={`badge text-bg-${state.color}`}>{state.label}</span>
                    <span className={`small ${s.camera.warnings > 0 ? 'text-danger fw-bold' : 'text-muted'}`}>
                      {s.camera.warnings}/{s.camera.max_warnings} warnings
                    </span>
                  </div>
                  {s.camera.alert_count > 0 && (
                    <button type="button" className="btn btn-sm btn-link p-0 mt-1" onClick={() => showAlerts(s)}>
                      View {s.camera.alert_count} saved photo{s.camera.alert_count === 1 ? '' : 's'}
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {openSession && (
        <div className="modal d-block" tabIndex="-1" style={{ backgroundColor: 'rgba(0,0,0,0.6)', zIndex: 1055 }}>
          <div className="modal-dialog modal-lg modal-dialog-scrollable modal-dialog-centered">
            <div className="modal-content rounded-4">
              <div className="modal-header">
                <h5 className="modal-title fw-bold">Camera alerts: {openSession.candidate_name}</h5>
                <button type="button" className="btn-close" aria-label="Close" onClick={() => setOpenSession(null)} />
              </div>
              <div className="modal-body">
                {alertsStatus === 'loading' && <p className="text-muted mb-0">Loading photos...</p>}
                {alertsStatus === 'error' && <p className="text-danger mb-0">The photos could not be loaded.</p>}
                <div className="row g-3">
                  {alerts.map((a) => (
                    <div key={a.id} className="col-6 col-md-4">
                      <div className="border rounded-3 overflow-hidden">
                        <Photo src={a.photo} name={openSession.candidate_name} />
                        <div className="p-2 small">
                          <div className="fw-semibold text-dark">
                            {ALERT_LABELS[a.kind]}
                            {a.warning_number ? ` (warning ${a.warning_number})` : ''}
                          </div>
                          <div className="text-muted">{new Date(a.created_at).toLocaleString()}</div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
                {role === 'admin' && (
                  <p className="text-muted small mt-3 mb-0">Saved photos are deleted after 30 days.</p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default CameraFeed;
