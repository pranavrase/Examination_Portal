import React, { useState } from 'react';
import { generateAiQuestions } from '../../api/examinerApi';
import { getApiError } from '../../utils/apiError';

const TYPE_LABELS = {
  aptitude: 'Aptitude',
  reasoning: 'Logical Reasoning',
  technical: 'Technical',
  coding: 'Coding',
};

let nextKey = 1;

/**
 * Generates draft questions with AI and lets the examiner check, edit or remove them.
 * Nothing is saved until the exam itself is saved.
 *
 * @param {Object} props
 * @param {Object} props.counts - number of questions wanted for each type, e.g. { aptitude: 10 }
 * @param {Array} props.questions - current drafts
 * @param {Function} props.onChange - state setter for the drafts
 */
const AiQuestionBuilder = ({ counts, questions, onChange }) => {
  const [topic, setTopic] = useState('');
  const [difficulty, setDifficulty] = useState('medium');
  const [progress, setProgress] = useState(null);
  const [errors, setErrors] = useState([]);

  const wanted = Object.entries(counts).filter(([, count]) => count > 0);

  const generate = async () => {
    setErrors([]);
    for (const [kind, count] of wanted) {
      setProgress(`Writing ${count} ${TYPE_LABELS[kind]} question${count === 1 ? '' : 's'}...`);
      try {
        const { questions: drafts } = await generateAiQuestions({ kind, count, difficulty, topic: topic.trim() || null });
        onChange((prev) => {
          const existing = new Set(prev.map((q) => q.question_text.trim().toLowerCase()));
          const fresh = drafts.filter((q) => !existing.has(q.question_text.trim().toLowerCase()));
          return [...prev, ...fresh.map((q) => ({ ...q, key: nextKey++ }))];
        });
        if (drafts.length < count) {
          setErrors((prev) => [...prev, `${TYPE_LABELS[kind]}: only ${drafts.length} of ${count} questions were usable.`]);
        }
      } catch (err) {
        setErrors((prev) => [...prev, `${TYPE_LABELS[kind]}: ${getApiError(err, 'Questions could not be generated.')}`]);
      }
    }
    setProgress(null);
  };

  const update = (key, changes) =>
    onChange((prev) => prev.map((q) => (q.key === key ? { ...q, ...changes } : q)));

  const updateItem = (question, field, index, changes) =>
    update(question.key, {
      [field]: question[field].map((item, i) => (i === index ? { ...item, ...changes } : item)),
    });

  return (
    <div id="ai-question-builder">
      <div className="row g-3 align-items-end">
        <div className="col-md-6">
          <label className="form-label small fw-semibold text-muted" htmlFor="ai-topic">Topic (optional)</label>
          <input
            id="ai-topic"
            type="text"
            maxLength={200}
            className="form-control"
            placeholder="e.g. Percentages and profit"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
          />
        </div>
        <div className="col-md-3">
          <label className="form-label small fw-semibold text-muted" htmlFor="ai-difficulty">Difficulty</label>
          <select id="ai-difficulty" className="form-select" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>
        </div>
        <div className="col-md-3">
          <button
            type="button"
            id="btn-generate-ai"
            className="btn btn-primary w-100"
            onClick={generate}
            disabled={Boolean(progress) || wanted.length === 0}
          >
            <i className="bi bi-stars me-1" />
            {questions.length ? 'Generate More' : 'Generate'}
          </button>
        </div>
      </div>

      {progress && (
        <div className="d-flex align-items-center gap-2 small text-primary mt-3" role="status">
          <span className="spinner-border spinner-border-sm" />
          {progress} This can take up to a minute.
        </div>
      )}
      {errors.length > 0 && (
        <div className="alert alert-warning small mt-3 mb-0" role="alert">
          {errors.map((message) => <div key={message}>{message}</div>)}
        </div>
      )}

      {questions.length > 0 && (
        <>
          <div className="alert alert-warning border-0 small mt-3 mb-3">
            <i className="bi bi-exclamation-triangle-fill me-2" />
            Check every answer: AI can be wrong. Only the questions left here are used, and they are saved to your
            question bank with the exam.
          </div>
          <div className="d-flex flex-column gap-3">
            {questions.map((q, number) => (
              <div key={q.key} className="card border p-3 rounded-3 ai-question">
                <div className="d-flex align-items-center gap-2 mb-2">
                  <span className="fw-bold">{number + 1}.</span>
                  <span className="badge text-bg-secondary">{TYPE_LABELS[q.category]}</span>
                  <label className="small text-muted ms-auto" htmlFor={`ai-marks-${q.key}`}>Marks</label>
                  <input
                    id={`ai-marks-${q.key}`}
                    type="number"
                    min="0.5"
                    step="0.5"
                    className="form-control form-control-sm"
                    style={{ width: 76 }}
                    value={q.marks}
                    onChange={(e) => update(q.key, { marks: e.target.value })}
                  />
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-danger"
                    aria-label={`Remove question ${number + 1}`}
                    onClick={() => onChange((prev) => prev.filter((item) => item.key !== q.key))}
                  >
                    <i className="bi bi-trash3" />
                  </button>
                </div>

                <textarea
                  className="form-control mb-2"
                  rows={q.question_type === 'coding' ? 1 : 2}
                  aria-label={`Question ${number + 1} text`}
                  value={q.question_text}
                  onChange={(e) => update(q.key, { question_text: e.target.value })}
                />

                {q.question_type === 'mcq' ? (
                  q.options.map((option, index) => (
                    <div key={index} className="input-group input-group-sm mb-1">
                      <span className="input-group-text">
                        <input
                          type="radio"
                          className="form-check-input mt-0"
                          name={`ai-correct-${q.key}`}
                          aria-label={`Option ${index + 1} is correct`}
                          checked={option.is_correct}
                          onChange={() =>
                            update(q.key, { options: q.options.map((o, i) => ({ ...o, is_correct: i === index })) })
                          }
                        />
                      </span>
                      <input
                        type="text"
                        className={`form-control ${option.is_correct ? 'border-success fw-semibold' : ''}`}
                        aria-label={`Option ${index + 1}`}
                        value={option.option_text}
                        onChange={(e) => updateItem(q, 'options', index, { option_text: e.target.value })}
                      />
                    </div>
                  ))
                ) : (
                  <>
                    <textarea
                      className="form-control form-control-sm mb-2"
                      rows={5}
                      aria-label="Problem statement"
                      value={q.problem_statement}
                      onChange={(e) => update(q.key, { problem_statement: e.target.value })}
                    />
                    <input
                      type="text"
                      className="form-control form-control-sm mb-2"
                      aria-label="Constraints"
                      placeholder="Constraints"
                      value={q.constraints || ''}
                      onChange={(e) => update(q.key, { constraints: e.target.value })}
                    />
                    <div className="row g-2 small text-muted fw-semibold">
                      <div className="col-6">Input</div>
                      <div className="col-6">Expected output</div>
                    </div>
                    {q.test_cases.map((testCase, index) => (
                      <div key={index} className="row g-2 mb-1">
                        {['input', 'expected_output'].map((field) => (
                          <div key={field} className="col-6">
                            <textarea
                              className="form-control form-control-sm font-monospace"
                              rows={2}
                              aria-label={`Test case ${index + 1} ${field === 'input' ? 'input' : 'expected output'}`}
                              value={testCase[field]}
                              onChange={(e) => updateItem(q, 'test_cases', index, { [field]: e.target.value })}
                            />
                          </div>
                        ))}
                      </div>
                    ))}
                    <div className="small text-muted">Students see the first test case. The others stay hidden.</div>
                  </>
                )}

                {q.explanation && (
                  <div className="small text-muted mt-2">
                    <strong>AI's working (only you see this):</strong> {q.explanation}
                  </div>
                )}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
};

/** First problem that would stop the drafts from being saved, or null. */
export const findDraftProblem = (questions) => {
  for (const [index, q] of questions.entries()) {
    const name = `Question ${index + 1}`;
    if (!q.question_text.trim()) return `${name} has no text.`;
    if (!(Number(q.marks) > 0)) return `${name} needs marks above 0.`;
    if (q.question_type === 'mcq') {
      const answers = q.options.map((o) => o.option_text.trim().toLowerCase());
      if (answers.some((a) => !a)) return `${name} has an empty option.`;
      if (new Set(answers).size !== answers.length) return `${name} has two identical options.`;
    } else {
      if (!q.problem_statement.trim()) return `${name} has no problem statement.`;
      if (q.test_cases.some((t) => !t.expected_output.trim())) return `${name} has an empty expected output.`;
    }
  }
  return null;
};

export default AiQuestionBuilder;
