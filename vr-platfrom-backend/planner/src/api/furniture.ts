import request from './request';
import { FurnitureData } from '../types';

interface FurnitureListResponse {
  data: FurnitureData[];
  total: number;
  page: number;
  page_size: number;
}

export async function fetchFurnitureList(page = 1, pageSize = 10) {
  const response = await request.get<unknown, FurnitureListResponse>(
    '/api/furniture/list',
    { params: { page, page_size: pageSize } },
  );
  return response.data;
}
