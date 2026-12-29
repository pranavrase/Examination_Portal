import React, { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useExaminer } from '../../context/ExaminerContext';
import { generateExamPaper, saveReviewedPaper } from '../../api/examinerApi';
import { getApiError } from '../../utils/apiError';
import { toLocalInput, toUtc } from '../../utils/examWindow';
import AiQuestionBuilder, { findDraftProblem } from './AiQuestionBuilder';

const CATEGORIES = [
  { id: 'aptitude', label: 'Aptitude' },
  { id: 'reasoning', label: 'Logical Reasoning' },
  { id: 'technical', label: 'Technical Core' },
  { id: 'coding', label: 'Programming / Coding' },
  { id: 'mixed', label: 'Mixed Evaluation' },
];

// A saved exam's category can be a label or missing; anything unknown shows every question type
const toCategoryId = (value) => (CATEGORIES.some((c) => c.id === value) ? value : 'mixed');

const INSTRUCTION_PRESETS = [
  {
    label: 'Standard Assessment',
    icon: 'bi-card-checklist',
    text: `1. Ensure a stable internet connection and quiet environment before starting.\n2. Do not switch tabs, refresh, or minimize the browser window during the examination.\n3. Keep track of the countdown timer at the top of your screen.\n4. You can flag questions for review and return to them before final submission.\n5. Click "Submit Exam" once you have answered all questions or your time expires.`,
  },
  {
    label: 'Coding & Anti-Cheat',
    icon: 'bi-shield-check',
    text: `1. Fullscreen proctoring mode is strictly enforced. Leaving full-screen or switching applications triggers security violations.\n2. Only the integrated code editor and specified standard libraries are permitted.\n3. Ensure your code passes all custom and hidden test cases before advancing.\n4. Any form of plagiarism or external assistance will lead to automatic disqualification.`,
  },
  {
    label: 'Negative Marking Alert',
    icon: 'bi-exclamation-octagon',
    text: `1. This examination implements negative marking for incorrect answers.\n2. Carefully read each question before answering. Unattempted questions carry zero penalty.\n3. Make sure to confirm each selection before proceeding to subsequent sections.`,
  },
];

const TYPE_LABELS = { aptitude: 'Aptitude', reasoning: 'Logical Reasoning', technical: 'Technical', coding: 'Coding' };

/** Tells the examiner when the question bank had fewer questions than asked for. */
const describeShortages = (shortages = []) =>
  shortages.map((s) => `${TYPE_LABELS[s.type]}: ${s.available} of ${s.requested}`).join('\n');

const ExamFormModal = ({ exam, onClose }) => {
  const { addExam, editExam, actionLoading, actionError } = useExaminer();
  const isEdit = Boolean(exam);
  const [autoGenSuccess, setAutoGenSuccess] = useState(null);
  const [autoGenLoading, setAutoGenLoading] = useState(false);

  // Distribution states
  const [distAptitude, setDistAptitude] = useState(10);
  const [distReasoning, setDistReasoning] = useState(10);
  const [distTechnical, setDistTechnical] = useState(10);
  const [distCoding, setDistCoding] = useState(2);

  // Where the questions come from: 'keep' (a saved exam's own), 'bank' (stored) or 'ai' (generated, then reviewed)
  const [questionSource, setQuestionSource] = useState(isEdit ? 'keep' : 'bank');
  const [currentCount, setCurrentCount] = useState(exam?.question_count ?? 0);
  const [aiQuestions, setAiQuestions] = useState([]);
  const [paperError, setPaperError] = useState(null);
  const [savingPaper, setSavingPaper] = useState(false);
  // Set once a new exam is saved, so trying again after an error doesn't create it twice
  const [createdExamId, setCreatedExamId] = useState(null);

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    watch,
    formState: { errors },
  } = useForm({
    defaultValues: {
      title: exam?.title || '',
      description: exam?.description || '',
      category: toCategoryId(exam?.category),
      status: exam?.status || 'published',
      assign_all_students: true,
      duration_minutes: exam?.duration_minutes ?? exam?.settings?.duration_minutes ?? 60,
      total_marks: exam?.total_marks ?? exam?.settings?.total_marks ?? 100,
      passing_percentage: exam?.passing_percentage ?? exam?.settings?.passing_percentage ?? 40,
      negative_marking_ratio: exam?.negative_marking_ratio ?? exam?.settings?.negative_marking_ratio ?? 0.25,
      max_attempts: exam?.max_attempts || 1,
      randomize_questions: exam?.randomize_questions ?? exam?.settings?.randomize_questions ?? true,
      randomize_options: exam?.randomize_options ?? exam?.settings?.randomize_options ?? true,
      // On for new exams; saved exams keep their own setting
      camera_required: exam ? exam.camera_required ?? exam.settings?.camera_required ?? false : true,
      show_result_immediately: exam?.show_result_immediately ?? true,
      scheduled_start: toLocalInput(exam?.scheduled_start),
      scheduled_end: toLocalInput(exam?.scheduled_end),
      instructions: exam ? exam.instructions || '' : INSTRUCTION_PRESETS[0].text,
    },
  });

  // Only the chosen type's questions are shown and used; Mixed Evaluation uses all of them
  const category = watch('category');
  const cameraRequired = watch('camera_required');
  const [startAt, endAt, durationMinutes] = watch(['scheduled_start', 'scheduled_end', 'duration_minutes']);
  const windowMinutes = startAt && endAt ? (new Date(endAt) - new Date(startAt)) / 60000 : null;
  const usesType = (type) => category === 'mixed' || category === type;
  const paperCounts = {
    aptitude_count: usesType('aptitude') ? distAptitude : 0,
    reasoning_count: usesType('reasoning') ? distReasoning : 0,
    technical_count: usesType('technical') ? distTechnical : 0,
    coding_count: usesType('coding') ? distCoding : 0,
  };

  const maxMcq = questionSource === 'ai' ? 25 : 50;
  const maxCoding = questionSource === 'ai' ? 5 : 10;
  const usedAiQuestions = aiQuestions.filter((q) => usesType(q.category));

  const chooseSource = (source) => {
    setQuestionSource(source);
    setPaperError(null);
    if (source === 'ai') {
      // The AI writes fewer questions at a time
      setDistAptitude((n) => Math.min(n, 25));
      setDistReasoning((n) => Math.min(n, 25));
      setDistTechnical((n) => Math.min(n, 25));
      setDistCoding((n) => Math.min(n, 5));
    }
  };

  useEffect(() => {
    if (exam) {
      reset({
        title: exam.title || '',
        description: exam.description || '',
        category: toCategoryId(exam.category),
        status: exam.status || 'published',
        assign_all_students: true,
        duration_minutes: exam.duration_minutes ?? exam.settings?.duration_minutes ?? 60,
        total_marks: exam.total_marks ?? exam.settings?.total_marks ?? 100,
        passing_percentage: exam.passing_percentage ?? exam.settings?.passing_percentage ?? 40,
        negative_marking_ratio: exam.negative_marking_ratio ?? exam.settings?.negative_marking_ratio ?? 0.25,
        max_attempts: exam.max_attempts || 1,
        randomize_questions: exam.randomize_questions ?? exam.settings?.randomize_questions ?? true,
        randomize_options: exam.randomize_options ?? exam.settings?.randomize_options ?? true,
        camera_required: exam.camera_required ?? exam.settings?.camera_required ?? false,
        show_result_immediately: exam.show_result_immediately ?? true,
        scheduled_start: toLocalInput(exam.scheduled_start),
        scheduled_end: toLocalInput(exam.scheduled_end),
        instructions: exam.instructions || '',
      });
    }
  }, [exam, reset]);

  const onSubmit = async (data) => {
    setPaperError(null);
    if (questionSource === 'ai') {
      const problem = usedAiQuestions.length
        ? findDraftProblem(usedAiQuestions)
        : 'Generate at least one AI question first, or use stored questions.';
      if (problem) {
        setPaperError(problem);
        return;
      }
    }
    try {
      const payload = {
        title: data.title,
        description: data.description,
        instructions: data.instructions,
        status: data.status || 'published',
        assign_all_students: Boolean(data.assign_all_students),
        scheduled_start: toUtc(data.scheduled_start),
        scheduled_end: toUtc(data.scheduled_end),
        settings: {
          duration_minutes: Number(data.duration_minutes),
          total_marks: Number(data.total_marks),
          passing_percentage: Number(data.passing_percentage),
          negative_marking_ratio: Number(data.negative_marking_ratio),
          randomize_questions: Boolean(data.randomize_questions),
          randomize_options: Boolean(data.randomize_options),
          camera_required: Boolean(data.camera_required),
        },
      };

      let savedExam;
      const existingId = exam?.id || createdExamId;
      if (existingId) {
        savedExam = await editExam(existingId, payload);
      } else {
        savedExam = await addExam(payload);
        setCreatedExamId(savedExam?.id ?? null);
      }

      if (questionSource === 'ai') {
        setSavingPaper(true);
        try {
          await saveReviewedPaper(
            savedExam.id,
            usedAiQuestions.map(({ key, explanation, ...question }) => ({ ...question, marks: Number(question.marks) }))
          );
        } catch (err) {
          setPaperError(`The exam was saved, but its questions were not: ${getApiError(err, 'please try again.')}`);
          return;
        } finally {
          setSavingPaper(false);
        }
        onClose();
        return;
      }

      // If user configured automated paper distribution and exam has an ID
      if (questionSource === 'bank' && savedExam?.id && totalQuestionsSum > 0) {
        try {
          const paper = await generateExamPaper(savedExam.id, paperCounts);
          if (paper.shortages?.length) {
            alert(`The exam was saved, but the question bank has too few questions:\n${describeShortages(paper.shortages)}`);
          }
        } catch (err) {
          alert(`The exam was saved, but its questions were not added: ${getApiError(err, 'please try again.')}`);
        }
      }

      onClose();
    } catch (_) { }
  };

  const handleTriggerPaperAssembly = async () => {
    if (!exam?.id) return;
    try {
      setAutoGenLoading(true);
      setAutoGenSuccess(null);
      const res = await generateExamPaper(exam.id, paperCounts);
      setAutoGenSuccess(res?.message || 'Exam paper successfully assembled!');
      // The new questions are saved; saving the form must not pick others again
      setCurrentCount(res?.total_selected ?? 0);
      setQuestionSource('keep');
      if (res?.shortages?.length) {
        alert(`The question bank has too few questions:\n${describeShortages(res.shortages)}`);
      }
    } catch (err) {
      alert('Failed to assemble paper: ' + (err?.response?.data?.detail || err.message));
    } finally {
      setAutoGenLoading(false);
    }
  };

  const totalQuestionsSum = Object.values(paperCounts).reduce((sum, count) => sum + count, 0);

  return (
    <div
      className="modal d-block"
      tabIndex="-1"
      style={{ backgroundColor: 'rgba(0,0,0,0.5)', zIndex: 1050 }}
      id="exam-form-modal"
    >
      <div className="modal-dialog modal-lg modal-dialog-scrollable modal-dialog-centered">
        <div className="modal-content border-0 shadow-lg rounded-4 overflow-hidden">
          {/* Header */}
          <div className="modal-header bg-dark text-white border-0 p-4">
            <div>
              <span className="badge bg-warning text-dark mb-1 text-uppercase fw-semibold">
                {isEdit ? 'Configure Examination' : 'New Examination'}
              </span>
              <h5 className="modal-title fw-bold mb-0 text-white">
                {isEdit ? `Edit: ${exam.title}` : 'Create New Examination'}
              </h5>
            </div>
            <button
              type="button"
              className="btn-close btn-close-white ms-auto"
              aria-label="Close"
              onClick={onClose}
            />
          </div>

          {/* Body */}
          <form
            onSubmit={handleSubmit(onSubmit)}
            className="d-flex flex-column overflow-hidden"
            style={{ minHeight: 0 }}
          >
            <div className="modal-body p-4" style={{ overflowY: 'auto' }}>
              {actionError && (
                <div className="alert alert-danger border-0 rounded-3 mb-4">
                  <i className="bi bi-exclamation-triangle-fill me-2" />
                  {actionError}
                </div>
              )}

              {autoGenSuccess && (
                <div className="alert alert-success border-0 rounded-3 mb-4">
                  <i className="bi bi-check-circle-fill me-2" />
                  {autoGenSuccess}
                </div>
              )}

              {/* ── Examination Setup ── */}
              <section className="d-flex flex-column gap-3">
                <h6 className="fw-bold mb-0 pb-2 border-bottom d-flex align-items-center gap-2">
                  <i className="bi bi-sliders text-primary" /> Examination Setup
                </h6>
                {/* Examination Name */}
                <div>
                  <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                    Examination Name <span className="text-danger">*</span>
                  </label>
                  <input
                    type="text"
                    className={`form-control rounded-3 ${errors.title ? 'is-invalid' : ''}`}
                    placeholder="e.g. Aptitude & Technical Algorithms Assessment"
                    {...register('title', { required: 'Examination title is required' })}
                  />
                  {errors.title && (
                    <div className="invalid-feedback">{errors.title.message}</div>
                  )}
                </div>

                {/* Category & Duration */}
                <div className="row g-3">
                  <div className="col-md-6">
                    <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                      Category
                    </label>
                    <select className="form-select rounded-3" {...register('category')}>
                      {CATEGORIES.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="col-md-6">
                    <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                      Duration (Minutes) <span className="text-danger">*</span>
                    </label>
                    <div className="input-group">
                      <input
                        type="number"
                        className="form-control rounded-start-3"
                        min="5"
                        max="360"
                        {...register('duration_minutes', { required: true, min: 5 })}
                      />
                      <span className="input-group-text bg-light rounded-end-3">mins</span>
                    </div>
                  </div>
                </div>

                {/* Total Marks & Passing Marks / Percentage */}
                <div className="row g-3">
                  <div className="col-md-4">
                    <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                      Total Marks
                    </label>
                    <input
                      type="number"
                      className="form-control rounded-3"
                      min="1"
                      {...register('total_marks', { required: true, min: 1 })}
                    />
                  </div>
                  <div className="col-md-4">
                    <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                      Passing %
                    </label>
                    <div className="input-group">
                      <input
                        type="number"
                        className="form-control rounded-start-3"
                        min="0"
                        max="100"
                        {...register('passing_percentage', { required: true })}
                      />
                      <span className="input-group-text bg-light rounded-end-3">%</span>
                    </div>
                  </div>
                  <div className="col-md-4">
                    <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                      Negative Marking Ratio
                    </label>
                    <select className="form-select rounded-3" {...register('negative_marking_ratio')}>
                      <option value="0">No Negative Marking (0.0)</option>
                      <option value="0.25">0.25 (25% penalty)</option>
                      <option value="0.33">0.33 (33% penalty)</option>
                      <option value="0.5">0.50 (50% penalty)</option>
                      <option value="1">1.00 (100% penalty)</option>
                    </select>
                  </div>
                </div>

                {/* Scheduling (Start & End Date/Time) */}
                <div className="row g-3">
                  <div className="col-md-6">
                    <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                      Test Opens (From)
                    </label>
                    <input
                      type="datetime-local"
                      className="form-control rounded-3"
                      {...register('scheduled_start')}
                    />
                  </div>
                  <div className="col-md-6">
                    <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                      Test Closes (To)
                    </label>
                    <input
                      type="datetime-local"
                      className={`form-control rounded-3 ${errors.scheduled_end ? 'is-invalid' : ''}`}
                      {...register('scheduled_end', {
                        validate: (value, form) => {
                          if (!value) return true;
                          if (form.scheduled_start && value <= form.scheduled_start) return 'The end must be after the start';
                          if (!isEdit && new Date(value) <= new Date()) return 'The end must be in the future';
                          return true;
                        },
                      })}
                    />
                    {errors.scheduled_end && <div className="invalid-feedback">{errors.scheduled_end.message}</div>}
                  </div>
                  <div className="col-12 mt-1 small text-muted">
                    Students can open the exam only between these times. At the closing time, exams still in progress are
                    submitted automatically. Leave a field empty for no limit.
                    {windowMinutes > 0 && windowMinutes < Number(durationMinutes) && (
                      <div className="text-warning fw-semibold">
                        This window is shorter than the {durationMinutes} minute duration, so students get less time.
                      </div>
                    )}
                  </div>
                </div>

                {/* Camera */}
                <div
                  className={`p-3 rounded-3 border d-flex align-items-center gap-3 ${
                    cameraRequired ? 'border-success bg-success bg-opacity-10' : 'border-secondary bg-light'
                  }`}
                >
                  <i className={`bi fs-3 ${cameraRequired ? 'bi-camera-video-fill text-success' : 'bi-camera-video-off text-secondary'}`} />
                  <div className="flex-grow-1">
                    <label className="fw-semibold mb-0" htmlFor="camera_required">
                      Camera monitoring: {cameraRequired ? 'ON' : 'OFF'}
                    </label>
                    <div className="text-muted small">
                      {cameraRequired
                        ? 'Students must turn on their camera. The exam is submitted after 3 warnings for no face.'
                        : 'Students will not be asked for their camera.'}
                    </div>
                  </div>
                  <div className="form-check form-switch fs-4 mb-0">
                    <input className="form-check-input" type="checkbox" id="camera_required" {...register('camera_required')} />
                  </div>
                </div>

                {/* Description */}
                <div>
                  <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                    Description / Overview
                  </label>
                  <textarea
                    rows={2}
                    className="form-control rounded-3"
                    placeholder="Brief summary of the test scope and topics covered..."
                    {...register('description')}
                  />
                </div>

                {/* Publication & Candidate Access */}
                <div className="card border-primary border-opacity-25 bg-primary bg-opacity-10 p-3 rounded-3">
                  <h6 className="fw-bold text-primary mb-2 d-flex align-items-center gap-1.5">
                    <i className="bi bi-broadcast"></i> Student Portal Visibility & Publishing
                  </h6>
                  <div className="row g-3">
                    <div className="col-md-6">
                      <label className="form-label small fw-semibold text-muted text-uppercase mb-1">
                        Publication Status
                      </label>
                      <select className="form-select rounded-3 bg-white" {...register('status')}>
                        <option value="published">Active & Published (Visible in Student "My Exams")</option>
                        <option value="draft">Draft (Hidden from Students)</option>
                      </select>
                    </div>
                    <div className="col-md-6 d-flex align-items-center">
                      <div className="form-check form-switch pt-md-3">
                        <input
                          className="form-check-input"
                          type="checkbox"
                          id="assign_all_students"
                          {...register('assign_all_students')}
                        />
                        <label className="form-check-label small fw-semibold" htmlFor="assign_all_students">
                          Assign to all registered students
                        </label>
                        <div className="text-muted" style={{ fontSize: '0.75rem' }}>
                          Ensures students can view and start this exam immediately
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Toggles */}
                <div className="p-3 bg-light rounded-3 d-flex flex-column gap-2">
                  <div className="form-check form-switch">
                    <input
                      className="form-check-input"
                      type="checkbox"
                      id="randomize_questions"
                      {...register('randomize_questions')}
                    />
                    <label className="form-check-label small fw-semibold" htmlFor="randomize_questions">
                      Randomize question sequence for each candidate
                    </label>
                  </div>
                  <div className="form-check form-switch">
                    <input
                      className="form-check-input"
                      type="checkbox"
                      id="randomize_options"
                      {...register('randomize_options')}
                    />
                    <label className="form-check-label small fw-semibold" htmlFor="randomize_options">
                      Randomize MCQ answer options (A, B, C, D)
                    </label>
                  </div>
                  <div className="form-check form-switch">
                    <input
                      className="form-check-input"
                      type="checkbox"
                      id="show_result_immediately"
                      {...register('show_result_immediately')}
                    />
                    <label className="form-check-label small fw-semibold" htmlFor="show_result_immediately">
                      Enable instant result scorecard visibility after submission
                    </label>
                  </div>
                </div>
              </section>

              {/* ── Candidate Instructions ── */}
              <section className="d-flex flex-column gap-3 mt-4">
                <h6 className="fw-bold mb-0 pb-2 border-bottom d-flex align-items-center gap-2">
                  <i className="bi bi-card-checklist text-primary" /> Candidate Instructions
                </h6>
                <p className="text-muted small mb-0">
                  Shown to candidates in the exam lobby before they start the test.
                </p>

                {/* Quick Preset Templates */}
                <div>
                  <label className="form-label fw-semibold small text-muted text-uppercase mb-2">
                    Load Quick Presets / Templates:
                  </label>
                  <div className="d-flex flex-wrap gap-2">
                    {INSTRUCTION_PRESETS.map((preset, idx) => (
                      <button
                        key={idx}
                        type="button"
                        className="btn btn-sm btn-outline-secondary rounded-pill d-flex align-items-center gap-1.5"
                        onClick={() => setValue('instructions', preset.text, { shouldDirty: true })}
                      >
                        <i className={`bi ${preset.icon} text-primary`}></i>
                        {preset.label}
                      </button>
                    ))}
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-danger rounded-pill d-flex align-items-center gap-1.5 ms-auto"
                      onClick={() => setValue('instructions', '', { shouldDirty: true })}
                    >
                      <i className="bi bi-trash3"></i> Clear
                    </button>
                  </div>
                </div>

                {/* Textarea */}
                <div>
                  <label className="form-label fw-semibold small text-muted text-uppercase mb-1">
                    Instructions Text
                  </label>
                  <textarea
                    rows={6}
                    className="form-control rounded-3 font-monospace small"
                    placeholder="Type exam instructions, code of conduct, timing rules..."
                    {...register('instructions')}
                  />
                  <div className="form-text small text-muted">
                    Numbered lines or bullet points will be formatted as clear guidelines on the student exam lobby.
                  </div>
                </div>

              </section>

              {/* ── Question Distribution ── */}
              <section className="d-flex flex-column gap-3 mt-4">
                <h6 className="fw-bold mb-0 pb-2 border-bottom d-flex align-items-center gap-2">
                  <i className="bi bi-grid-3x3-gap-fill text-primary" /> Question Distribution
                </h6>
                <div className="btn-group w-100" role="group" aria-label="Question source">
                  {isEdit && (
                    <>
                      <input
                        type="radio"
                        className="btn-check"
                        name="question_source"
                        id="source-keep"
                        checked={questionSource === 'keep'}
                        onChange={() => chooseSource('keep')}
                      />
                      <label className="btn btn-outline-primary" htmlFor="source-keep">
                        <i className="bi bi-lock me-2" />
                        Keep Current Questions
                      </label>
                    </>
                  )}
                  <input
                    type="radio"
                    className="btn-check"
                    name="question_source"
                    id="source-bank"
                    checked={questionSource === 'bank'}
                    onChange={() => chooseSource('bank')}
                  />
                  <label className="btn btn-outline-primary" htmlFor="source-bank">
                    <i className="bi bi-database me-2" />
                    Use Stored Questions
                  </label>
                  <input
                    type="radio"
                    className="btn-check"
                    name="question_source"
                    id="source-ai"
                    checked={questionSource === 'ai'}
                    onChange={() => chooseSource('ai')}
                  />
                  <label className="btn btn-outline-primary" htmlFor="source-ai">
                    <i className="bi bi-stars me-2" />
                    Generate with AI
                  </label>
                </div>
                <div className="alert alert-info border-0 rounded-3 mb-3 small d-flex align-items-center gap-2">
                  <i className="bi bi-info-circle-fill fs-5" />
                  <span>
                    {questionSource === 'keep' &&
                      `This exam's ${currentCount} question${currentCount === 1 ? ' stays' : 's stay'} the same when you save. Choose another option only to replace them.`}
                    {isEdit && questionSource !== 'keep' && (
                      <strong className="d-block">Saving replaces all current questions of this exam.</strong>
                    )}
                    {questionSource === 'ai' &&
                      `Set how many questions you want (up to ${maxMcq} of each type, ${maxCoding} coding), then generate and check them below.`}
                    {questionSource === 'bank' &&
                      'Set how many questions you want. They are picked at random from the Question Bank.'}
                  </span>
                </div>

                {questionSource !== 'keep' && (
                <div className="card border p-3 rounded-3 mb-2">
                  <h6 className="fw-bold mb-3 d-flex justify-content-between align-items-center">
                    <span>Topic Distribution</span>
                    <span className="badge bg-primary rounded-pill">{totalQuestionsSum} Total Questions</span>
                  </h6>

                  <div className="row g-3">
                    {usesType('aptitude') && (
                      <div className="col-md-6">
                        <label className="form-label small fw-semibold text-muted">Aptitude Questions</label>
                        <div className="input-group">
                          <span className="input-group-text bg-light"><i className="bi bi-calculator text-primary" /></span>
                          <input
                            type="number"
                            min="0"
                            max={maxMcq}
                            className="form-control"
                            value={distAptitude}
                            onChange={(e) => setDistAptitude(Math.min(maxMcq, Math.max(0, parseInt(e.target.value) || 0)))}
                          />
                        </div>
                      </div>
                    )}

                    {usesType('reasoning') && (
                      <div className="col-md-6">
                        <label className="form-label small fw-semibold text-muted">Logical Reasoning</label>
                        <div className="input-group">
                          <span className="input-group-text bg-light"><i className="bi bi-puzzle text-info" /></span>
                          <input
                            type="number"
                            min="0"
                            max={maxMcq}
                            className="form-control"
                            value={distReasoning}
                            onChange={(e) => setDistReasoning(Math.min(maxMcq, Math.max(0, parseInt(e.target.value) || 0)))}
                          />
                        </div>
                      </div>
                    )}

                    {usesType('technical') && (
                      <div className="col-md-6">
                        <label className="form-label small fw-semibold text-muted">Technical CS Core</label>
                        <div className="input-group">
                          <span className="input-group-text bg-light"><i className="bi bi-cpu text-warning" /></span>
                          <input
                            type="number"
                            min="0"
                            max={maxMcq}
                            className="form-control"
                            value={distTechnical}
                            onChange={(e) => setDistTechnical(Math.min(maxMcq, Math.max(0, parseInt(e.target.value) || 0)))}
                          />
                        </div>
                      </div>
                    )}

                    {usesType('coding') && (
                      <div className="col-md-6">
                        <label className="form-label small fw-semibold text-muted">Programming / Coding</label>
                        <div className="input-group">
                          <span className="input-group-text bg-light"><i className="bi bi-code-slash text-success" /></span>
                          <input
                            type="number"
                            min="0"
                            max={maxCoding}
                            className="form-control"
                            value={distCoding}
                            onChange={(e) => setDistCoding(Math.min(maxCoding, Math.max(0, parseInt(e.target.value) || 0)))}
                          />
                        </div>
                      </div>
                    )}
                  </div>
                </div>
                )}

                {questionSource === 'ai' && (
                  <AiQuestionBuilder
                    counts={{
                      aptitude: paperCounts.aptitude_count,
                      reasoning: paperCounts.reasoning_count,
                      technical: paperCounts.technical_count,
                      coding: paperCounts.coding_count,
                    }}
                    questions={usedAiQuestions}
                    onChange={(change) => {
                      setPaperError(null);
                      setAiQuestions(change);
                    }}
                  />
                )}

                {isEdit && questionSource === 'bank' && (
                  <div className="d-flex justify-content-end">
                    <button
                      type="button"
                      className="btn btn-outline-primary btn-sm rounded-3 d-flex align-items-center gap-2"
                      onClick={handleTriggerPaperAssembly}
                      disabled={autoGenLoading}
                    >
                      {autoGenLoading ? (
                        <span className="spinner-border spinner-border-sm" />
                      ) : (
                        <i className="bi bi-magic" />
                      )}
                      Auto-Assemble Exam Paper Now
                    </button>
                  </div>
                )}
              </section>
            </div>

            {paperError && (
              <div className="alert alert-danger rounded-0 border-0 mb-0 small px-4" role="alert" id="paper-error">
                {paperError}
              </div>
            )}

            {/* Footer */}
            <div className="modal-footer border-0 bg-light p-3 px-4">
              <button
                type="button"
                className="btn btn-outline-secondary rounded-3 px-4"
                onClick={onClose}
                disabled={actionLoading}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="btn btn-primary rounded-3 px-4 d-flex align-items-center gap-2"
                disabled={actionLoading || savingPaper}
              >
                {actionLoading || savingPaper ? (
                  <>
                    <span className="spinner-border spinner-border-sm" />
                    Saving...
                  </>
                ) : (
                  <>
                    <i className="bi bi-check-lg" />
                    {isEdit ? 'Update Examination' : 'Create Examination'}
                  </>
                )}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

export default ExamFormModal;
