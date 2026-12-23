import { type Upload, type Download } from './useLocalMail';

// React Native Web uses the browser's built-in picker and download UI.
export function pickFiles(limit: number, remaining: number): Promise<Upload[]> {
  return new Promise((resolve, reject) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.multiple = true;
    input.oncancel = () => resolve([]);
    input.onchange = async () => {
      const files = Array.from(input.files ?? []);
      if (
        files.length > limit ||
        files.reduce((n, f) => n + f.size, 0) > remaining
      ) {
        reject(Error('Attach up to 8 files totaling 1 MiB.'));
        return;
      }
      try {
        const uploads = await Promise.all(
          files.map(async (f) => {
            const data = await new Promise<string>((done, fail) => {
              const reader = new FileReader();
              reader.onerror = () => fail(Error('Could not read the file.'));
              reader.onload = () => done(String(reader.result).split(',')[1]);
              reader.readAsDataURL(f);
            });
            return {
              name: f.name.normalize('NFC'),
              size: f.size,
              type: f.type || 'application/octet-stream',
              data,
            };
          })
        );
        resolve(uploads);
      } catch (e) {
        reject(e);
      }
    };
    input.click();
  });
}

export async function saveFile(file: Download): Promise<void> {
  const data = Uint8Array.from(atob(file.data), (c) => c.charCodeAt(0));
  const hash = Array.from(
    new Uint8Array(await crypto.subtle.digest('SHA-256', data)),
    (b) => b.toString(16).padStart(2, '0')
  ).join('');
  if (hash !== file.sha256 || data.length !== file.size)
    throw Error('The file changed.');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(
    new Blob([data], { type: 'application/octet-stream' })
  );
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
