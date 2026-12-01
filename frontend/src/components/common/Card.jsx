import React from 'react';

export const Card = ({ children, className = '', hover = false, ...props }) => {
  return (
    <div
      className={`bg-white border border-brand-border rounded-xl shadow-xs ${
        hover ? 'hover:shadow-md hover:border-slate-300 transition-all' : ''
      } ${className}`}
      {...props}
    >
      {children}
    </div>
  );
};

export const CardHeader = ({ title, subtitle, action, className = '' }) => (
  <div className={`p-5 border-b border-brand-border flex items-center justify-between ${className}`}>
    <div>
      <h3 className="text-base font-semibold text-brand-text">{title}</h3>
      {subtitle && <p className="text-xs text-brand-textMuted mt-0.5">{subtitle}</p>}
    </div>
    {action && <div>{action}</div>}
  </div>
);

export const CardBody = ({ children, className = '' }) => (
  <div className={`p-5 ${className}`}>{children}</div>
);

export const CardFooter = ({ children, className = '' }) => (
  <div className={`p-4 bg-slate-50/70 border-t border-brand-border rounded-b-xl flex items-center justify-end gap-2 ${className}`}>
    {children}
  </div>
);

export default Card;
