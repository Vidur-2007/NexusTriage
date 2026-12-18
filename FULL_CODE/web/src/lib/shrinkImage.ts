/**
 * Shrink a photo in the browser before upload (paper form scan): longest side at most `maxSide`, JPEG.
 * Phone photos (4000 px, 3–6 MB) upload in a fraction of the time. EXIF orientation is baked in.
 * Falls back to the original file when the browser cannot decode it (the server then reports why).
 */
export async function shrinkImage(file: Blob, maxSide = 2200, quality = 0.85): Promise<Blob> {
  if (typeof createImageBitmap !== 'function') return file
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const k = Math.min(1, maxSide / Math.max(bmp.width, bmp.height))
    if (k === 1 && file.type === 'image/jpeg' && file.size < 2_500_000) {
      bmp.close()
      return file
    }
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bmp.width * k)
    canvas.height = Math.round(bmp.height * k)
    const ctx = canvas.getContext('2d')
    if (!ctx) {
      bmp.close()
      return file
    }
    ctx.drawImage(bmp, 0, 0, canvas.width, canvas.height)
    bmp.close()
    return await new Promise<Blob>((resolve) => canvas.toBlob((b) => resolve(b ?? file), 'image/jpeg', quality))
  } catch {
    return file
  }
}
