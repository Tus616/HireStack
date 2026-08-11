import api from './api';

function filenameFromDisposition(disposition, fallback) {
  const match = /filename\*=UTF-8''([^;]+)/i.exec(disposition || '');
  if (match?.[1]) return decodeURIComponent(match[1]);
  return fallback;
}

async function assertPdfBlob(blob, contentType, popup) {
  if (!contentType.includes('application/pdf')) {
    if (popup) popup.close();
    window.alert('Resume could not be opened because the server did not return a PDF file.');
    const error = new Error('The server did not return a PDF file.');
    error.userVisible = true;
    throw error;
  }
  const signature = await blob.slice(0, 5).text();
  if (signature !== '%PDF-') {
    if (popup) popup.close();
    window.alert('Resume could not be opened because the PDF file appears to be invalid or corrupted.');
    const error = new Error('The server returned an invalid PDF file.');
    error.userVisible = true;
    throw error;
  }
}

export async function openAuthenticatedBlob(path, fallbackFilename = 'resume.pdf') {
  const popup = window.open('about:blank', '_blank');
  if (popup) {
    popup.document.title = fallbackFilename;
    popup.document.body.innerHTML = '<p style="font-family: system-ui; padding: 24px;">Loading resume...</p>';
  }
  try {
    const response = await api.get(path, { responseType: 'blob' });
    const contentType = response.headers?.['content-type'] || response.data?.type || '';
    await assertPdfBlob(response.data, contentType, popup);
    const blobUrl = URL.createObjectURL(response.data);
    if (popup) {
      popup.location.replace(blobUrl);
      window.setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
      return;
    }
    window.alert('Popup was blocked. Use Download Resume instead, or allow popups for this site.');
    URL.revokeObjectURL(blobUrl);
  } catch (error) {
    if (popup) popup.close();
    const detail = error?.response?.data?.detail;
    const message = typeof detail === 'string' ? detail : detail?.message;
    if (!error?.userVisible) {
      window.alert(message || error?.message || 'Resume could not be opened.');
    }
    throw error;
  }
}

export async function downloadAuthenticatedBlob(path, fallbackFilename = 'download.pdf') {
  const response = await api.get(path, { responseType: 'blob' });
  const contentType = response.headers?.['content-type'] || response.data?.type || '';
  await assertPdfBlob(response.data, contentType, null);
  const blobUrl = URL.createObjectURL(response.data);
  const filename = filenameFromDisposition(response.headers?.['content-disposition'], fallbackFilename);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
}
