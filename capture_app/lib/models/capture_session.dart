import 'dart:math';

class CaptureRecord {
  const CaptureRecord({
    required this.passIndex,
    required this.segmentIndex,
    required this.fileName,
    required this.yawDegrees,
    required this.tiltDegrees,
    required this.sharpness,
    required this.capturedAt,
  });

  final int passIndex;
  final int segmentIndex;
  final String fileName;
  final double yawDegrees;
  final double tiltDegrees;
  final double sharpness;
  final DateTime capturedAt;

  Map<String, dynamic> toJson() {
    return {
      'pass': passIndex + 1,
      'segment': segmentIndex,
      'file': fileName,
      'yaw_degrees': double.parse(yawDegrees.toStringAsFixed(2)),
      'tilt_degrees': double.parse(tiltDegrees.toStringAsFixed(2)),
      'sharpness': double.parse(sharpness.toStringAsFixed(2)),
      'captured_at': capturedAt.toIso8601String(),
    };
  }
}

class CaptureSession {
  CaptureSession({DateTime? startedAt})
    : startedAt = startedAt ?? DateTime.now() {
    _covered = List.generate(
      passCount,
      (_) => List<bool>.filled(segmentCount, false),
    );
  }

  static const int segmentCount = 36;
  static const int passCount = 3;
  static const int targetPhotos = 90;
  static const double segmentAngle = 2 * pi / segmentCount;

  static const List<String> passLabels = [
    'Low pass',
    'Level pass',
    'High pass',
  ];

  static const List<String> passHints = [
    'Tilt the phone slightly down',
    'Keep the phone level',
    'Tilt the phone slightly up',
  ];

  final DateTime startedAt;
  final List<CaptureRecord> _captures = [];
  late final List<List<bool>> _covered;

  int _passIndex = 0;
  int _revision = 0;
  DateTime? _completedAt;

  int get passIndex => _passIndex;
  int get revision => _revision;
  int get photoCount => _captures.length;
  int get totalCovered => _covered.fold(
    0,
    (total, pass) => total + pass.where((value) => value).length,
  );
  int get currentPassCovered =>
      isComplete ? 0 : _covered[_passIndex].where((value) => value).length;
  bool get isComplete => _passIndex >= passCount;
  bool get passComplete => !isComplete && currentPassCovered == segmentCount;
  DateTime? get completedAt => _completedAt;
  List<CaptureRecord> get captures => List.unmodifiable(_captures);
  String get currentPassLabel =>
      isComplete ? 'Complete' : passLabels[_passIndex];
  String get currentPassHint =>
      isComplete ? 'Scan complete' : passHints[_passIndex];
  double get progress => (photoCount / targetPhotos).clamp(0.0, 1.0);

  bool isCovered(int pass, int segment) {
    if (pass < 0 || pass >= passCount) {
      return false;
    }
    if (segment < 0 || segment >= segmentCount) {
      return false;
    }
    return _covered[pass][segment];
  }

  String fileNameFor(int pass, int segment) {
    final passLabel = (pass + 1).toString();
    final segmentLabel = segment.toString().padLeft(2, '0');
    return 'pass${passLabel}_seg$segmentLabel.jpg';
  }

  int segmentForYaw(double yawRadians, double startYawRadians) {
    final relative = _wrapSigned(yawRadians - startYawRadians);
    final raw = (relative / segmentAngle).round();
    return raw % segmentCount;
  }

  double angleErrorForSegment(
    double yawRadians,
    double startYawRadians,
    int segment,
  ) {
    final relative = _wrapSigned(yawRadians - startYawRadians);
    final target = segment * segmentAngle;
    return _wrapSigned(relative - target).abs();
  }

  double relativeYaw(double yawRadians, double startYawRadians) {
    return _wrapSigned(yawRadians - startYawRadians);
  }

  void markCaptured(CaptureRecord record) {
    if (record.passIndex < 0 || record.passIndex >= passCount) {
      return;
    }
    if (record.segmentIndex < 0 || record.segmentIndex >= segmentCount) {
      return;
    }
    _covered[record.passIndex][record.segmentIndex] = true;
    _captures.removeWhere(
      (existing) =>
          existing.passIndex == record.passIndex &&
          existing.segmentIndex == record.segmentIndex,
    );
    _captures.add(record);
    _revision++;
  }

  void advancePass() {
    if (_passIndex < passCount) {
      _passIndex++;
      _revision++;
      if (_passIndex >= passCount) {
        _completedAt = DateTime.now();
      }
    }
  }

  void finishEarly() {
    if (_passIndex < passCount) {
      _passIndex = passCount;
      _completedAt = DateTime.now();
      _revision++;
    }
  }

  Map<String, dynamic> toJson() {
    return {
      'started_at': startedAt.toIso8601String(),
      'completed_at': _completedAt?.toIso8601String(),
      'pass_count': passCount,
      'segment_count': segmentCount,
      'target_photos': targetPhotos,
      'photo_count': photoCount,
      'coverage': _covered,
      'captures': _captures.map((record) => record.toJson()).toList(),
    };
  }

  static double _wrapSigned(double angle) {
    final value = angle % (2 * pi);
    if (value > pi) {
      return value - 2 * pi;
    }
    return value;
  }
}
