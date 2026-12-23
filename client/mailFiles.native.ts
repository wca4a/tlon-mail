import * as DocumentPicker from 'expo-document-picker';
import { Directory, File, Paths } from 'expo-file-system';
import { Platform, Share } from 'react-native';

import { type Upload, type Download } from './useLocalMail';

export async function pickFiles(
  limit: number,
  remaining: number
): Promise<Upload[]> {
  const picked = await DocumentPicker.getDocumentAsync({
    multiple: true,
    copyToCacheDirectory: true,
  });
  if (picked.canceled) return [];
  const files = picked.assets.map((asset) => ({
    asset,
    file: new File(asset.uri),
  }));
  if (
    files.length > limit ||
    files.reduce((n, f) => n + f.file.size, 0) > remaining
  ) {
    throw Error('Attach up to 8 files totaling 1 MiB.');
  }
  return Promise.all(
    files.map(async ({ asset, file }) => ({
      name: asset.name.normalize('NFC'),
      size: file.size,
      type: asset.mimeType || 'application/octet-stream',
      data: await file.base64(),
    }))
  );
}

export async function saveFile(file: Download): Promise<void> {
  if (!file.name || /[\\/]/.test(file.name) || file.name.startsWith('.')) {
    throw Error('Invalid file name.');
  }
  if (Platform.OS === 'android') {
    const directory = await Directory.pickDirectoryAsync();
    const target = directory.createFile(file.name, 'application/octet-stream');
    target.write(file.data, { encoding: 'base64' });
    return;
  }
  const folder = new Directory(Paths.cache, 'mail-' + Date.now().toString(36));
  folder.create();
  try {
    const target = new File(folder, file.name);
    target.write(file.data, { encoding: 'base64' });
    await Share.share({ url: target.uri });
  } finally {
    if (folder.exists) folder.delete();
  }
}
