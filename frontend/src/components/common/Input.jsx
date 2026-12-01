import React from 'react';

export const Input = ({
  label,
  error,
  helperText,
  id,
  type = 'text',
  className = '',
  required = false,
  ...props
}) => {
  return (
    <div className="w-full">
      {label && (
        <label htmlFor={id} className="block text-xs font-semibold text-slate-700 mb-1">
          {label} {required && <span className="text-brand-error">*</span>}
        </label>
      )}
      <input
        id={id}
        type={type}
        className={`w-full rounded-lg border px-3 py-2 text-sm ${
          className.includes('text-') ? '' : 'text-slate-900'
        } placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-primary transition-all ${
          error
            ? 'border-brand-error focus:ring-brand-error'
            : 'border-slate-300 hover:border-slate-400'
        } ${className}`}
        {...props}
      />
      {error ? (
        <p className="mt-1 text-xs text-brand-error">{error}</p>
      ) : helperText ? (
        <p className="mt-1 text-xs text-slate-500">{helperText}</p>
      ) : null}
    </div>
  );
};

export const TextArea = ({
  label,
  error,
  helperText,
  id,
  rows = 4,
  className = '',
  required = false,
  ...props
}) => {
  return (
    <div className="w-full">
      {label && (
        <label htmlFor={id} className="block text-xs font-semibold text-slate-700 mb-1">
          {label} {required && <span className="text-brand-error">*</span>}
        </label>
      )}
      <textarea
        id={id}
        rows={rows}
        className={`w-full rounded-lg border px-3 py-2 text-sm ${
          className.includes('text-') ? '' : 'text-slate-900'
        } placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-primary transition-all ${
          error
            ? 'border-brand-error focus:ring-brand-error'
            : 'border-slate-300 hover:border-slate-400'
        } ${className}`}
        {...props}
      />
      {error ? (
        <p className="mt-1 text-xs text-brand-error">{error}</p>
      ) : helperText ? (
        <p className="mt-1 text-xs text-slate-500">{helperText}</p>
      ) : null}
    </div>
  );
};

export default Input;
