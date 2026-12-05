import 'dart:math';

import 'package:flutter_test/flutter_test.dart';
import 'package:polyte_capture/models/capture_session.dart';

void main() {
  test('starts empty with the expected dimensions', () {
    final session = CaptureSession(startedAt: DateTime(2026, 1, 2, 3, 4, 5));
    expect(session.passIndex, 0);
    expect(session.photoCount, 0);
    expect(session.totalCovered, 0);
    expect(session.isComplete, isFalse);
    expect(session.progress, 0);
    expect(CaptureSession.segmentCount, 36);
    expect(CaptureSession.passCount, 3);
  });

  test('maps yaw to segments across the ring', () {
    final session = CaptureSession();
    expect(session.segmentForYaw(0, 0), 0);
    expect(session.segmentForYaw(10 * pi / 180, 0), 1);
    expect(session.segmentForYaw(180 * pi / 180, 0), 18);
    expect(session.segmentForYaw(350 * pi / 180, 0), 35);
    expect(session.segmentForYaw(-10 * pi / 180, 0), 35);
  });

  test('wraps the angle error around the ring', () {
    final session = CaptureSession();
    final error = session.angleErrorForSegment(355 * pi / 180, 0, 0);
    expect(error, closeTo(5 * pi / 180, 1e-9));
    final wrapped = session.relativeYaw(350 * pi / 180, 0);
    expect(wrapped, closeTo(-10 * pi / 180, 1e-9));
  });

  test('marks a capture and replaces a duplicate angle', () {
    final session = CaptureSession();
    session.markCaptured(
      CaptureRecord(
        passIndex: 0,
        segmentIndex: 0,
        fileName: 'pass1_seg00.jpg',
        yawDegrees: 0,
        tiltDegrees: 12,
        sharpness: 100,
        capturedAt: DateTime(2026),
      ),
    );
    expect(session.isCovered(0, 0), isTrue);
    expect(session.photoCount, 1);
    expect(session.currentPassCovered, 1);

    session.markCaptured(
      CaptureRecord(
        passIndex: 0,
        segmentIndex: 0,
        fileName: 'pass1_seg00.jpg',
        yawDegrees: 1,
        tiltDegrees: 13,
        sharpness: 120,
        capturedAt: DateTime(2026, 1, 2),
      ),
    );
    expect(session.photoCount, 1);
    expect(session.captures.single.sharpness, 120);
  });

  test('advances after a full pass', () {
    final session = CaptureSession();
    for (var segment = 0; segment < CaptureSession.segmentCount; segment++) {
      session.markCaptured(
        CaptureRecord(
          passIndex: 0,
          segmentIndex: segment,
          fileName: session.fileNameFor(0, segment),
          yawDegrees: segment * 10,
          tiltDegrees: 10,
          sharpness: 100,
          capturedAt: DateTime(2026),
        ),
      );
    }
    expect(session.passComplete, isTrue);
    expect(session.currentPassCovered, CaptureSession.segmentCount);
    session.advancePass();
    expect(session.passIndex, 1);
    expect(session.passComplete, isFalse);
    expect(session.isComplete, isFalse);
  });

  test('finishEarly completes the session and keeps coverage', () {
    final session = CaptureSession();
    session.markCaptured(
      CaptureRecord(
        passIndex: 0,
        segmentIndex: 5,
        fileName: 'pass1_seg05.jpg',
        yawDegrees: 50,
        tiltDegrees: 8,
        sharpness: 90,
        capturedAt: DateTime(2026),
      ),
    );
    session.finishEarly();
    expect(session.isComplete, isTrue);
    expect(session.completedAt, isNotNull);
    expect(session.totalCovered, 1);
  });

  test('formats file names and serializes coverage', () {
    final session = CaptureSession(startedAt: DateTime(2026, 1, 2, 3, 4, 5));
    expect(session.fileNameFor(0, 0), 'pass1_seg00.jpg');
    expect(session.fileNameFor(2, 35), 'pass3_seg35.jpg');
    final json = session.toJson();
    expect(json['pass_count'], 3);
    expect(json['segment_count'], 36);
    expect((json['coverage'] as List).length, 3);
    expect(((json['coverage'] as List).first as List).length, 36);
  });
}
