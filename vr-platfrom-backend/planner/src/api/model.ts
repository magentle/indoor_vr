import request from './request';

export async function fetchGlbModel(modelId: string): Promise<Blob> {
  return request.post<unknown, Blob>(
    '/api/assets/model',
    { id: modelId, type: 'model' },
    { responseType: 'blob' },
  );
}
