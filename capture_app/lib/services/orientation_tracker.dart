import 'dart:async';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:sensors_plus/sensors_plus.dart';

class OrientationTracker extends ChangeNotifier {
  StreamSubscription<GyroscopeEvent>? _gyroscopeSubscription;
  StreamSubscription<AccelerometerEvent>? _accelerometerSubscription;

  double _yaw = 0;
  double _tiltDegrees = 0;
  double _tiltZ = 0;
  double _angularSpeed = 0;
  DateTime? _lastGyroscopeTimestamp;
  bool _gyroscopeSeen = false;
  bool _accelerometerSeen = false;

  double get yaw => _yaw;
  double get tiltDegrees => _tiltDegrees;
  double get tiltZ => _tiltZ;
  double get angularSpeed => _angularSpeed;
  bool get isReady => _gyroscopeSeen && _accelerometerSeen;

  void start() {
    _gyroscopeSubscription ??=
        gyroscopeEventStream(samplingPeriod: SensorInterval.gameInterval)
            .listen(
              _handleGyroscope,
              onError: (Object error) {
                _gyroscopeSeen = false;
                debugPrint('Gyroscope unavailable: $error');
                notifyListeners();
              },
            );
    _accelerometerSubscription ??=
        accelerometerEventStream(samplingPeriod: SensorInterval.gameInterval)
            .listen(
              _handleAccelerometer,
              onError: (Object error) {
                _accelerometerSeen = false;
                debugPrint('Accelerometer unavailable: $error');
                notifyListeners();
              },
            );
  }

  void stop() {
    _gyroscopeSubscription?.cancel();
    _accelerometerSubscription?.cancel();
    _gyroscopeSubscription = null;
    _accelerometerSubscription = null;
    _lastGyroscopeTimestamp = null;
    _gyroscopeSeen = false;
    _accelerometerSeen = false;
    notifyListeners();
  }

  void resetYaw() {
    _yaw = 0;
    _lastGyroscopeTimestamp = null;
    notifyListeners();
  }

  void _handleGyroscope(GyroscopeEvent event) {
    final previous = _lastGyroscopeTimestamp;
    _lastGyroscopeTimestamp = event.timestamp;
    if (previous != null) {
      final seconds =
          event.timestamp.difference(previous).inMicroseconds / 1000000.0;
      if (seconds > 0 && seconds < 0.25) {
        _yaw = _wrapSigned(_yaw + event.y * seconds);
      }
    }
    _angularSpeed = sqrt(
      event.x * event.x + event.y * event.y + event.z * event.z,
    );
    _gyroscopeSeen = true;
    notifyListeners();
  }

  void _handleAccelerometer(AccelerometerEvent event) {
    final magnitude = sqrt(
      event.x * event.x + event.y * event.y + event.z * event.z,
    );
    if (magnitude > 0.1) {
      final normalizedY = (event.y / magnitude).clamp(-1.0, 1.0);
      _tiltDegrees = acos(normalizedY) * 180 / pi;
      _tiltZ = event.z / magnitude;
    }
    _accelerometerSeen = true;
    notifyListeners();
  }

  @override
  void dispose() {
    _gyroscopeSubscription?.cancel();
    _accelerometerSubscription?.cancel();
    super.dispose();
  }

  static double _wrapSigned(double angle) {
    final value = angle % (2 * pi);
    if (value > pi) {
      return value - 2 * pi;
    }
    return value;
  }
}
