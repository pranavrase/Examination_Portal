import React, { useState, useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { requestSignupOTP } from '../../api/authApi';
import AuthFormError from '../../components/auth/AuthFormError';
import { EMAIL_REGEX } from '../../utils/validators';

const RegisterPage = () => {
  const { register: registerUser } = useAuth();
  const navigate = useNavigate();

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [apiError, setApiError] = useState(null);
  const [step, setStep] = useState('details'); // 'details', 'otp'
  const [details, setDetails] = useState(null);
  const [otpEmail, setOtpEmail] = useState('');
  const [resendIn, setResendIn] = useState(0);
  const [isResending, setIsResending] = useState(false);
  const [successMessage, setSuccessMessage] = useState(null);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm({
    defaultValues: {
      fullName: '',
      email: '',
      password: '',
      confirmPassword: '',
      role: 'student',
    },
  });

  const {
    register: registerOTP,
    handleSubmit: handleSubmitOTP,
    reset: resetOTP,
    formState: { errors: otpErrors, isSubmitting: isSubmittingOTP },
  } = useForm({ defaultValues: { otp: '' } });

  const passwordValue = watch('password');

  useEffect(() => {
    if (resendIn <= 0) return undefined;
    const timer = setTimeout(() => setResendIn(resendIn - 1), 1000);
    return () => clearTimeout(timer);
  }, [resendIn]);

  const sendOTP = async (email) => {
    const response = await requestSignupOTP({ email });
    setOtpEmail(email);
    setResendIn(60);
    resetOTP();
    setSuccessMessage(response?.message || 'An OTP has been sent to your email address.');
  };

  // Step 1: keep the details and email a code to the address
  const onSubmit = async (data) => {
    setApiError(null);
    setSuccessMessage(null);
    const email = data.email.trim().toLowerCase();
    try {
      // Coming back without changing the email: the last code still works
      if (email !== otpEmail || resendIn === 0) {
        await sendOTP(email);
      }
      setDetails({
        full_name: data.fullName.trim(),
        email,
        password: data.password,
        role: data.role,
      });
      setStep('otp');
    } catch (err) {
      setApiError(err);
    }
  };

  const onResendOTP = async () => {
    setApiError(null);
    setSuccessMessage(null);
    setIsResending(true);
    try {
      await sendOTP(otpEmail);
    } catch (err) {
      setApiError(err);
    } finally {
      setIsResending(false);
    }
  };

  // Step 2: the account is created only with the correct code
  const onOTPSubmit = async (data) => {
    setApiError(null);
    setSuccessMessage(null);
    try {
      await registerUser({ ...details, otp: data.otp });

      // Navigate to login page with registration success indicator
      navigate('/login', {
        state: { message: 'Account created successfully! Please sign in.' },
      });
    } catch (err) {
      setApiError(err);
    }
  };

  const onEditDetails = () => {
    setApiError(null);
    setSuccessMessage(null);
    setStep('details');
  };

  const renderOTPStep = () => (
    <form key="otp" onSubmit={handleSubmitOTP(onOTPSubmit)} noValidate>
      <div className="mb-3">
        <label className="form-label" htmlFor="otp">
          Enter 6-Digit OTP
        </label>
        <div className="input-group">
          <span className="input-group-text">
            <i className="bi bi-shield-lock"></i>
          </span>
          <input
            id="otp"
            type="text"
            inputMode="numeric"
            maxLength="6"
            className={`form-control ${otpErrors.otp ? 'is-invalid' : ''}`}
            placeholder="123456"
            autoComplete="one-time-code"
            {...registerOTP('otp', {
              required: 'OTP is required',
              pattern: {
                value: /^\d{6}$/,
                message: 'Please enter a valid 6-digit OTP',
              },
            })}
          />
          {otpErrors.otp && (
            <div className="invalid-feedback">{otpErrors.otp.message}</div>
          )}
        </div>
      </div>

      <div className="mb-4">
        <small className="text-muted">
          OTP sent to <strong>{otpEmail}</strong>. Check your spam folder if you can't find it.
        </small>
      </div>

      <button
        type="submit"
        className="btn btn-primary w-100 mb-3 d-flex align-items-center justify-content-center"
        disabled={isSubmittingOTP}
      >
        {isSubmittingOTP ? (
          <>
            <span className="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
            Creating Account...
          </>
        ) : (
          <>
            Verify & Create Account <i className="bi bi-arrow-right ms-2"></i>
          </>
        )}
      </button>

      <div className="text-center mb-3">
        <button
          type="button"
          className="btn btn-link p-0 text-decoration-none"
          onClick={onResendOTP}
          disabled={resendIn > 0 || isResending || isSubmittingOTP}
        >
          {resendIn > 0 ? (
            <span className="text-muted">Resend OTP in {resendIn}s</span>
          ) : (
            <span className="text-primary">{isResending ? 'Sending OTP...' : 'Resend OTP'}</span>
          )}
        </button>
      </div>

      <div className="text-center">
        <button
          type="button"
          className="btn btn-link p-0 auth-link fs-7 d-inline-flex align-items-center"
          onClick={onEditDetails}
        >
          <i className="bi bi-arrow-left me-1"></i> Change Email or Details
        </button>
      </div>
    </form>
  );

  return (
    <div>
      <div className="mb-4">
        <h3 className="fw-bold text-dark mb-1">
          {step === 'otp' ? 'Verify Your Email' : 'Create Account'}
        </h3>
        <p className="text-muted">
          {step === 'otp'
            ? 'Enter the 6-digit OTP we sent you to finish creating your account.'
            : 'Register to start taking tests or managing examinations'}
        </p>
      </div>

      <AuthFormError error={apiError} onClose={() => setApiError(null)} />

      {successMessage && (
        <div
          className="alert alert-success d-flex align-items-start shadow-sm border-0 rounded-3 my-3"
          role="alert"
        >
          <i className="bi bi-check-circle-fill flex-shrink-0 me-2 mt-1 fs-5"></i>
          <div className="flex-grow-1 fs-6">{successMessage}</div>
        </div>
      )}

      {step === 'otp' && renderOTPStep()}

      {step === 'details' && (
      <form key="details" onSubmit={handleSubmit(onSubmit)} noValidate>
        {/* Full Name Field */}
        <div className="mb-3">
          <label className="form-label" htmlFor="fullName">
            Full Name
          </label>
          <div className="input-group">
            <span className="input-group-text">
              <i className="bi bi-person"></i>
            </span>
            <input
              id="fullName"
              type="text"
              className={`form-control ${errors.fullName ? 'is-invalid' : ''}`}
              placeholder="John Doe"
              {...register('fullName', {
                required: 'Full name is required',
                minLength: {
                  value: 2,
                  message: 'Name must be at least 2 characters',
                },
              })}
            />
            {errors.fullName && (
              <div className="invalid-feedback">{errors.fullName.message}</div>
            )}
          </div>
        </div>

        {/* Email Field */}
        <div className="mb-3">
          <label className="form-label" htmlFor="email">
            Email Address
          </label>
          <div className="input-group">
            <span className="input-group-text">
              <i className="bi bi-envelope"></i>
            </span>
            <input
              id="email"
              type="email"
              className={`form-control ${errors.email ? 'is-invalid' : ''}`}
              placeholder="name@example.com"
              autoComplete="email"
              {...register('email', {
                required: 'Email address is required',
                pattern: {
                  value: EMAIL_REGEX,
                  message: 'Please enter a valid email address',
                },
              })}
            />
            {errors.email && (
              <div className="invalid-feedback">{errors.email.message}</div>
            )}
          </div>
        </div>

        {/* Role Selection Field */}
        <div className="mb-3">
          <label className="form-label" htmlFor="role">
            Account Role
          </label>
          <div className="input-group">
            <span className="input-group-text">
              <i className="bi bi-person-badge"></i>
            </span>
            <select
              id="role"
              className={`form-select ${errors.role ? 'is-invalid' : ''}`}
              {...register('role', { required: 'Please select a role' })}
            >
              <option value="student">Student / Candidate</option>
            </select>
            {errors.role && (
              <div className="invalid-feedback">{errors.role.message}</div>
            )}
          </div>
        </div>

        {/* Password Field */}
        <div className="mb-3">
          <label className="form-label" htmlFor="password">
            Password
          </label>
          <div className="input-group">
            <span className="input-group-text">
              <i className="bi bi-key"></i>
            </span>
            <input
              id="password"
              type={showPassword ? 'text' : 'password'}
              className={`form-control password-input-has-toggle ${
                errors.password ? 'is-invalid' : ''
              }`}
              placeholder="Minimum 8 characters"
              autoComplete="new-password"
              {...register('password', {
                required: 'Password is required',
                minLength: {
                  value: 8,
                  message: 'Password must be at least 8 characters long',
                },
              })}
            />
            <button
              type="button"
              className="btn password-toggle-btn"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowPassword(!showPassword)}
            >
              <i className={`bi ${showPassword ? 'bi-eye-slash' : 'bi-eye'}`}></i>
            </button>
            {errors.password && (
              <div className="invalid-feedback d-block">{errors.password.message}</div>
            )}
          </div>
        </div>

        {/* Confirm Password Field */}
        <div className="mb-4">
          <label className="form-label" htmlFor="confirmPassword">
            Confirm Password
          </label>
          <div className="input-group">
            <span className="input-group-text">
              <i className="bi bi-check-circle"></i>
            </span>
            <input
              id="confirmPassword"
              type={showConfirmPassword ? 'text' : 'password'}
              className={`form-control password-input-has-toggle ${
                errors.confirmPassword ? 'is-invalid' : ''
              }`}
              placeholder="Re-enter password"
              autoComplete="new-password"
              {...register('confirmPassword', {
                required: 'Please confirm your password',
                validate: (value) =>
                  value === passwordValue || 'Passwords do not match',
              })}
            />
            <button
              type="button"
              className="btn password-toggle-btn"
              aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowConfirmPassword(!showConfirmPassword)}
            >
              <i
                className={`bi ${
                  showConfirmPassword ? 'bi-eye-slash' : 'bi-eye'
                }`}
              ></i>
            </button>
            {errors.confirmPassword && (
              <div className="invalid-feedback d-block">
                {errors.confirmPassword.message}
              </div>
            )}
          </div>
        </div>

        {/* Submit Button */}
        <button
          type="submit"
          className="btn btn-primary w-100 mb-3 d-flex align-items-center justify-content-center"
          disabled={isSubmitting}
        >
          {isSubmitting ? (
            <>
              <span
                className="spinner-border spinner-border-sm me-2"
                role="status"
                aria-hidden="true"
              ></span>
              Sending OTP...
            </>
          ) : (
            <>
              Continue <i className="bi bi-arrow-right ms-2"></i>
            </>
          )}
        </button>

        {/* Link to Login */}
        <div className="text-center">
          <span className="text-muted me-1 fs-7">Already have an account?</span>
          <Link to="/login" className="auth-link fs-7">
            Sign in
          </Link>
        </div>
      </form>
      )}
    </div>
  );
};

export default RegisterPage;
