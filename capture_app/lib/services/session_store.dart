import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:archive/archive_io.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

import '../models/capture_session.dart';

class SessionStore {
  SessionStore._(this.directory, this.session);

  final Directory directory;
  final CaptureSession session;

  static Future<SessionStore> create(CaptureSession session) async {
    final documents = await getApplicationDocumentsDirectory();
    final root = Directory('${documents.path}${Platform.pathSeparator}Polyte');
    await root.create(recursive: true);
    final stamp = _timestamp(session.startedAt);
    var directory = Directory(
      '${root.path}${Platform.pathSeparator}session_$stamp',
    );
    var suffix = 1;
    while (await directory.exists()) {
      directory = Directory(
        '${root.path}${Platform.pathSeparator}session_${stamp}_$suffix',
      );
      suffix++;
    }
    await directory.create(recursive: true);
    return SessionStore._(directory, session);
  }

  Future<CaptureRecord> savePhoto({
    required int passIndex,
    required int segmentIndex,
    required Uint8List bytes,
    required double yawDegrees,
    required double tiltDegrees,
    required double sharpness,
  }) async {
    final fileName = session.fileNameFor(passIndex, segmentIndex);
    final file = File('${directory.path}${Platform.pathSeparator}$fileName');
    await file.writeAsBytes(bytes, flush: true);
    return CaptureRecord(
      passIndex: passIndex,
      segmentIndex: segmentIndex,
      fileName: fileName,
      yawDegrees: yawDegrees,
      tiltDegrees: tiltDegrees,
      sharpness: sharpness,
      capturedAt: DateTime.now(),
    );
  }

  Future<File> writeMetadata() async {
    final file = File('${directory.path}${Platform.pathSeparator}session.json');
    const encoder = JsonEncoder.withIndent('  ');
    await file.writeAsString(encoder.convert(session.toJson()), flush: true);
    return file;
  }

  Future<File> createZip() async {
    final zipPath =
        '${directory.path}${Platform.pathSeparator}polyte_session.zip';
    final files =
        directory
            .listSync()
            .whereType<File>()
            .where((file) => !file.path.toLowerCase().endsWith('.zip'))
            .toList()
          ..sort((left, right) => left.path.compareTo(right.path));

    final encoder = ZipFileEncoder();
    encoder.create(zipPath, level: ZipFileEncoder.gzip);
    try {
      for (final file in files) {
        final name = file.uri.pathSegments.last;
        await encoder.addFile(file, name);
      }
    } finally {
      await encoder.close();
    }
    return File(zipPath);
  }

  Future<void> shareZip() async {
    await writeMetadata();
    final zip = await createZip();
    await SharePlus.instance.share(
      ShareParams(
        files: [XFile(zip.path, mimeType: 'application/zip')],
        subject: 'Polyte photo session',
        text: '${session.photoCount} photos for 3D reconstruction.',
      ),
    );
  }

  static String _timestamp(DateTime value) {
    final year = value.year.toString().padLeft(4, '0');
    final month = value.month.toString().padLeft(2, '0');
    final day = value.day.toString().padLeft(2, '0');
    final hour = value.hour.toString().padLeft(2, '0');
    final minute = value.minute.toString().padLeft(2, '0');
    final second = value.second.toString().padLeft(2, '0');
    return '$year$month$day'
        '_'
        '$hour$minute$second';
  }
}
