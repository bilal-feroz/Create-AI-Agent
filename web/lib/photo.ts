/** Long enough to count the items, short enough to send from a hall with a bad connection. */
const LONGEST = 1568;

export type Photo = { media_type: "image/jpeg"; data: string; preview: string };

/** Draws the picture again in a smaller size. That also drops the hidden data, such as where it was taken. */
export async function shrink(file: Blob): Promise<Photo> {
  const picture = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, LONGEST / Math.max(picture.width, picture.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(picture.width * scale);
  canvas.height = Math.round(picture.height * scale);
  const pen = canvas.getContext("2d");
  if (!pen) throw new Error("This browser cannot read the picture");
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
  picture.close();
  const preview = canvas.toDataURL("image/jpeg", 0.82);
  return { media_type: "image/jpeg", data: preview.slice(preview.indexOf(",") + 1), preview };
}
