import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, ApiError } from './client'
import type { LessonMedia, MediaFile, MediaPurpose, Playback, SignedUrl, UploadCreated } from './types'

/** Client-side mirror of the API limits, for early feedback. The API enforces them too. */
const DOCUMENTS = {
  types: [
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'application/zip',
    'image/png',
    'image/jpeg',
  ],
  accept: '.pdf,.docx,.xlsx,.pptx,.zip,.png,.jpg,.jpeg',
  maxBytes: 50 * 1024 ** 2,
}

const IMAGES = {
  types: ['image/png', 'image/jpeg', 'image/webp'],
  accept: 'image/png,image/jpeg,image/webp',
  maxBytes: 5 * 1024 ** 2,
}

export const MEDIA_RULES: Record<MediaPurpose, { types: string[]; accept: string; maxBytes: number }> = {
  lesson_material: DOCUMENTS,
  assignment_attachment: DOCUMENTS,
  submission_file: DOCUMENTS,
  reward_image: IMAGES,
  certificate_image: IMAGES,
  lesson_video: {
    types: ['video/mp4', 'video/webm'],
    accept: 'video/mp4,video/webm',
    maxBytes: 2 * 1024 ** 3,
  },
}

const EXT_TYPES: Record<string, string> = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  zip: 'application/zip',
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  webp: 'image/webp',
  mp4: 'video/mp4',
  webm: 'video/webm',
}

/** Browsers often report "" or "application/x-zip-compressed": fall back to the extension. */
export function mimeOf(file: File): string {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  const byExt = EXT_TYPES[ext]
  if (file.type === 'application/x-zip-compressed') return 'application/zip'
  return file.type && Object.values(EXT_TYPES).includes(file.type) ? file.type : (byExt ?? file.type)
}

export class UploadAborted extends Error {}

/** PUT a blob to a presigned URL with progress. No credentials: storage is another origin. */
function putBlob(
  url: string,
  body: Blob,
  headers: Record<string, string>,
  signal: AbortSignal,
  onProgress: (loaded: number) => void,
): Promise<string> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', url)
    for (const [k, v] of Object.entries(headers)) xhr.setRequestHeader(k, v)
    xhr.upload.onprogress = (e) => onProgress(e.loaded)
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve(xhr.getResponseHeader('ETag') ?? '')
        : reject(new Error(`Storage answered ${xhr.status}`))
    xhr.onerror = () => reject(new Error('Storage is unreachable'))
    xhr.onabort = () => reject(new UploadAborted())
    signal.addEventListener('abort', () => xhr.abort(), { once: true })
    xhr.send(body)
  })
}

/**
 * Upload a file straight to storage: register it, send the bytes (one PUT or parallel
 * multipart parts), then ask the API to verify it. Cancelling removes the pending upload.
 */
export async function uploadFile(
  file: File,
  purpose: MediaPurpose,
  { signal, onProgress }: { signal: AbortSignal; onProgress: (fraction: number) => void },
): Promise<MediaFile> {
  const mime = mimeOf(file)
  const { data } = await api.post<UploadCreated>('/media/uploads', {
    filename: file.name,
    mime_type: mime,
    size: file.size,
    purpose,
  })
  const { media, upload } = data
  try {
    let parts: { part_number: number; etag: string }[] = []
    if (upload.method === 'put' && upload.url) {
      await putBlob(upload.url, file, upload.headers, signal, (loaded) => onProgress(loaded / file.size))
    } else {
      const size = upload.part_size ?? file.size
      const loaded = new Map<number, number>()
      const report = () => onProgress([...loaded.values()].reduce((a, b) => a + b, 0) / file.size)
      const queue = [...upload.parts]
      // Three parts in flight: fast on good links without starving the page.
      const worker = async () => {
        for (let part = queue.shift(); part; part = queue.shift()) {
          const start = (part.part_number - 1) * size
          const n = part.part_number
          const etag = await putBlob(part.url, file.slice(start, start + size), {}, signal, (l) => {
            loaded.set(n, l)
            report()
          })
          parts.push({ part_number: n, etag })
        }
      }
      await Promise.all([worker(), worker(), worker()])
      parts = parts.sort((a, b) => a.part_number - b.part_number)
    }
    const done = await api.post<MediaFile>(`/media/${media.id}/complete`, { parts }, { timeout: 120_000 })
    return done.data
  } catch (error) {
    if (!(error instanceof ApiError)) {
      // Network failure or cancel before verification: drop the pending record.
      void api.delete(`/media/${media.id}`).catch(() => undefined)
    }
    throw error
  }
}

/** Signed URL for playback or download. Fetched on demand; it expires within two hours. */
export async function fetchMediaUrl(mediaId: string, download = false): Promise<SignedUrl> {
  return (await api.get<SignedUrl>(`/media/${mediaId}/url`, { params: download ? { download: true } : {} })).data
}

export function useMediaUrl(mediaId: string | undefined) {
  return useQuery({
    queryKey: ['media-url', mediaId],
    queryFn: () => fetchMediaUrl(mediaId!),
    enabled: Boolean(mediaId),
    staleTime: 45 * 60_000,
    gcTime: 50 * 60_000,
    refetchOnWindowFocus: false,
  })
}

/** What the video player needs: signed original, HLS playlist path and poster. */
export function usePlayback(mediaId: string) {
  return useQuery({
    queryKey: ['playback', mediaId],
    queryFn: async () => (await api.get<Playback>(`/media/${mediaId}/playback`)).data,
    staleTime: 45 * 60_000,
    gcTime: 50 * 60_000,
    refetchOnWindowFocus: false,
  })
}

export function useReprocessVideo(lessonId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (mediaId: string) => (await api.post<MediaFile>(`/media/${mediaId}/reprocess`)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['lesson-media', lessonId] }),
  })
}

export function useLessonMedia(lessonId: string) {
  return useQuery({
    queryKey: ['lesson-media', lessonId],
    queryFn: async () => (await api.get<LessonMedia>(`/lessons/${lessonId}/media`)).data,
  })
}

export function useMyLessonMedia(lessonId: string) {
  return useQuery({
    queryKey: ['me', 'lesson-media', lessonId],
    queryFn: async () => (await api.get<LessonMedia>(`/me/lessons/${lessonId}/media`)).data,
  })
}

function useLessonMediaMutation<V>(lessonId: string, fn: (v: V) => Promise<LessonMedia>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: (media) => qc.setQueryData(['lesson-media', lessonId], media),
  })
}

export const useSetLessonVideo = (lessonId: string) =>
  useLessonMediaMutation(
    lessonId,
    async (mediaId: string | null) =>
      (await api.put<LessonMedia>(`/lessons/${lessonId}/video`, { media_id: mediaId })).data,
  )

export const useAddMaterial = (lessonId: string) =>
  useLessonMediaMutation(
    lessonId,
    async (mediaId: string) =>
      (await api.post<LessonMedia>(`/lessons/${lessonId}/materials`, { media_id: mediaId })).data,
  )

export const useRemoveMaterial = (lessonId: string) =>
  useLessonMediaMutation(
    lessonId,
    async (mediaId: string) => (await api.delete<LessonMedia>(`/lessons/${lessonId}/materials/${mediaId}`)).data,
  )
