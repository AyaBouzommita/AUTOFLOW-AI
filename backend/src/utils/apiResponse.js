export const sendSuccess = (res, data, statusCode = 200, message = null) => {
  return res.status(statusCode).json({
    success: true,
    ...(message && { message }),
    data
  });
};

export const sendError = (res, error, statusCode = 500, details = null) => {
  return res.status(statusCode).json({
    success: false,
    error: typeof error === 'string' ? error : error.message || 'An error occurred',
    ...(details && { details })
  });
};
