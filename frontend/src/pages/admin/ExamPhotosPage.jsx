import React, { useCallback, useEffect, useState } from 'react';
import { deleteExamPhotos, getExamPhotos } from '../../api/adminApi';
import PhotoViewer from '../../components/admin/PhotoViewer';
import { getApiError } from '../../utils/apiError';

const PAGE_SIZE = 12;
const NO_FILTERS = { student: '', exam: '', from: '', to: '' };

const KINDS = {
  no_face: 'No face',
  camera_off: 'Camera off',
  multiple_faces: 'More than one face',
};

/** Start of a chosen day in the admin's own time, as UTC. addDays = 1 gives the end of that day. */
const dayToUtc = (day, addDays = 0) => {
  const [year, month, date] = day.split('-').map(Number);
  return new Date(year, month - 1, date + addDays).toISOString();
};

const toQuery = ({ student, exam, from, to }) => ({
  ...(student && { student_id: Number(student) }),
  ...(exam && { exam_id: Number(exam) }),
  ...(from && { from_date: dayToUtc(from) }),
  ...(to && { to_date: dayToUtc(to, 1) }),
});

const countLabel = (count) => `${count} photo${count === 1 ? '' : 's'}`;

/** Admin page to look through the photos saved during exams and delete them by candidate, exam or date. */
const ExamPhotosPage = () => {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState([]);
  const [viewing, setViewing] = useState(null); // position in the list of the photo shown large
  const [loading, setLoading] = useState(true);
  const [deleting, setDeleting] = useState(false);
  const [message, setMessage] = useState(null);

  const load = useCallback(async (isCurrent = () => true) => {
    setLoading(true);
    try {
      const result = await getExamPhotos({ ...toQuery(filters), page, page_size: PAGE_SIZE });
      if (!isCurrent()) return;
      setData(result);
      setSelected([]);
      setViewing(null);
    } catch (err) {
      if (isCurrent()) setMessage({ type: 'danger', text: getApiError(err, 'The photos could not be loaded') });
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [filters, page]);

  useEffect(() => {
    let current = true;
    load(() => current);
    return () => {
      current = false;
    };
  }, [load]);

  const changeFilter = (name) => (e) => {
    setFilters({ ...filters, [name]: e.target.value });
    setPage(1);
    setMessage(null);
  };

  const toggle = (id) =>
    setSelected((ids) => (ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]));

  const remove = async (body, count) => {
    if (!window.confirm(`Permanently delete ${countLabel(count)}? This cannot be undone.`)) return;
    try {
      setDeleting(true);
      const { deleted } = await deleteExamPhotos(body);
      setMessage({ type: 'success', text: `${countLabel(deleted)} deleted` });
      if (page === 1) await load();
      else setPage(1);
    } catch (err) {
      setMessage({ type: 'danger', text: getApiError(err, 'The photos could not be deleted') });
    } finally {
      setDeleting(false);
    }
  };

  const closeViewer = useCallback(() => setViewing(null), []);

  const items = data?.items || [];
  const total = data?.total || 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const hasFilter = Object.values(filters).some(Boolean);
  const busy = loading || deleting;

  return (
    <div className="container-fluid px-0" id="exam-photos">
      <div className="mb-4">
        <span className="badge bg-danger mb-1 text-uppercase tracking-wider">Administrator Workspace</span>
        <h2 className="fw-bold mb-1 text-dark">Exam Photos</h2>
        <p className="text-muted mb-0">
          Photos saved with camera warnings during exams. Click a photo to view it large, or delete them by candidate, exam or date.
          Any left are deleted automatically after 30 days.
        </p>
      </div>

      {message && (
        <div className={`alert alert-${message.type} rounded-3`} role="alert">{message.text}</div>
      )}

      <div className="card border-0 shadow-sm rounded-4">
        <div className="card-body p-4">
          <div className="row g-3 align-items-end">
            <div className="col-12 col-md-6 col-xl-3">
              <label className="form-label small fw-semibold text-muted" htmlFor="photo-student">Candidate</label>
              <select id="photo-student" className="form-select" value={filters.student} onChange={changeFilter('student')}>
                <option value="">All candidates</option>
                {data?.students.map((s) => (
                  <option key={s.id} value={s.id}>{s.name} ({s.email})</option>
                ))}
              </select>
            </div>
            <div className="col-12 col-md-6 col-xl-3">
              <label className="form-label small fw-semibold text-muted" htmlFor="photo-exam">Exam</label>
              <select id="photo-exam" className="form-select" value={filters.exam} onChange={changeFilter('exam')}>
                <option value="">All exams</option>
                {data?.exams.map((e) => (
                  <option key={e.id} value={e.id}>{e.title}</option>
                ))}
              </select>
            </div>
            <div className="col-6 col-xl-2">
              <label className="form-label small fw-semibold text-muted" htmlFor="photo-from">From date</label>
              <input id="photo-from" type="date" className="form-control" value={filters.from} max={filters.to || undefined} onChange={changeFilter('from')} />
            </div>
            <div className="col-6 col-xl-2">
              <label className="form-label small fw-semibold text-muted" htmlFor="photo-to">To date</label>
              <input id="photo-to" type="date" className="form-control" value={filters.to} min={filters.from || undefined} onChange={changeFilter('to')} />
            </div>
            <div className="col-12 col-xl-2">
              <button
                type="button"
                className="btn btn-outline-secondary w-100"
                disabled={!hasFilter}
                onClick={() => {
                  setFilters(NO_FILTERS);
                  setPage(1);
                }}
              >
                Clear
              </button>
            </div>
          </div>

          <div className="d-flex flex-wrap align-items-center gap-2 my-4">
            <span className="fw-semibold text-dark me-auto">{loading && !data ? 'Loading...' : `${countLabel(total)} found`}</span>
            <button
              type="button"
              className="btn btn-sm btn-outline-danger"
              disabled={busy || selected.length === 0}
              onClick={() => remove({ ids: selected }, selected.length)}
            >
              <i className="bi bi-trash me-1" />
              Delete selected ({selected.length})
            </button>
            <button
              type="button"
              id="btn-delete-matching"
              className="btn btn-sm btn-danger"
              disabled={busy || !hasFilter || total === 0}
              title={hasFilter ? undefined : 'Choose a candidate, an exam or a date first'}
              onClick={() => remove(toQuery(filters), total)}
            >
              <i className="bi bi-trash-fill me-1" />
              {hasFilter ? `Delete all ${total} found` : 'Delete all found'}
            </button>
          </div>

          {!loading && items.length === 0 && (
            <div className="text-center text-muted py-5">
              <i className="bi bi-images fs-1 d-block mb-2 opacity-50" />
              {hasFilter ? 'No photos match these choices.' : 'No exam photos are saved.'}
            </div>
          )}

          <div className="row g-3">
            {items.map((p, position) => (
              <div key={p.id} className="col-6 col-md-4 col-xl-3">
                <div className={`border border-2 rounded-3 overflow-hidden h-100 ${selected.includes(p.id) ? 'border-danger' : ''}`}>
                  <button
                    type="button"
                    className="btn p-0 border-0 rounded-0 w-100 d-block"
                    aria-label={`View photo of ${p.student_name}`}
                    onClick={() => setViewing(position)}
                  >
                    {p.photo ? (
                      <img src={p.photo} alt="" className="w-100 d-block" style={{ aspectRatio: '4 / 3', objectFit: 'cover' }} />
                    ) : (
                      <span className="d-flex align-items-center justify-content-center bg-dark text-white small" style={{ aspectRatio: '4 / 3' }}>
                        No picture
                      </span>
                    )}
                  </button>
                  <div className="p-2 small">
                    <div className="fw-semibold text-dark text-truncate">{p.student_name}</div>
                    <div className="text-muted text-truncate">{p.exam_title}</div>
                    <div className="text-muted">{KINDS[p.kind] || p.kind}</div>
                    <div className="text-muted">{new Date(p.created_at).toLocaleString()}</div>
                    <div className="d-flex justify-content-between align-items-center mt-2">
                      <label className="d-flex align-items-center gap-2 text-dark" style={{ cursor: 'pointer' }}>
                        <input type="checkbox" className="form-check-input mt-0" checked={selected.includes(p.id)} onChange={() => toggle(p.id)} />
                        Select
                      </label>
                      <button type="button" className="btn btn-sm btn-outline-primary" onClick={() => setViewing(position)}>
                        <i className="bi bi-eye me-1" />
                        View
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {pages > 1 && (
            <div className="d-flex justify-content-center align-items-center gap-3 mt-4">
              <button type="button" className="btn btn-sm btn-outline-secondary" disabled={busy || page === 1} onClick={() => setPage(page - 1)}>
                Previous
              </button>
              <span className="text-muted small">Page {page} of {pages}</span>
              <button type="button" className="btn btn-sm btn-outline-secondary" disabled={busy || page >= pages} onClick={() => setPage(page + 1)}>
                Next
              </button>
            </div>
          )}
        </div>
      </div>

      {items[viewing] && (
        <PhotoViewer
          photo={items[viewing]}
          kindLabel={KINDS[items[viewing].kind] || items[viewing].kind}
          position={viewing}
          count={items.length}
          busy={busy}
          onMove={setViewing}
          onDelete={() => remove({ ids: [items[viewing].id] }, 1)}
          onClose={closeViewer}
        />
      )}
    </div>
  );
};

export default ExamPhotosPage;
