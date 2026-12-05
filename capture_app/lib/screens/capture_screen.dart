import 'dart:async';
import 'dart:io';
import 'dart:math';

import 'package:camera/camera.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../models/capture_session.dart';
import '../services/blur_detector.dart';
import '../services/orientation_tracker.dart';
import '../services/session_store.dart';
import '../widgets/coverage_ring.dart';

const Color _accent = Color(0xFF3DDC97);
const double _autoAngleRadians = 3.5 * pi / 180;
const double _maxAngularSpeed = 0.6;
const Duration _stableDuration = Duration(milliseconds: 350);
const Duration _captureCooldown = Duration(milliseconds: 900);

class CaptureScreen extends StatefulWidget {
  const CaptureScreen({super.key});

  @override
  State<CaptureScreen> createState() => _CaptureScreenState();
}

class _CaptureScreenState extends State<CaptureScreen>
    with WidgetsBindingObserver {
  final OrientationTracker _tracker = OrientationTracker();

  CameraController? _controller;
  Timer? _timer;
  CaptureSession? _session;
  SessionStore? _store;

  bool _isInitializingCamera = false;
  bool _isCapturing = false;
  bool _isSharing = false;
  bool _lastSensorReady = false;

  String? _cameraError;
  String _status = 'Starting camera...';
  String? _heldStatus;
  DateTime? _statusHoldUntil;
  DateTime? _stableSince;
  DateTime? _lastAutoAttempt;

  double _startYaw = 0;
  double _angleError = 0;
  int _currentSegment = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _tracker.start();
    unawaited(_initializeCamera());
    _timer = Timer.periodic(
      const Duration(milliseconds: 100),
      (_) => _evaluateTracking(),
    );
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    _tracker.dispose();
    unawaited(_controller?.dispose());
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused) {
      _tracker.stop();
      final controller = _controller;
      _controller = null;
      unawaited(controller?.dispose());
      return;
    }
    if (state == AppLifecycleState.resumed) {
      _tracker.start();
      unawaited(_initializeCamera());
    }
  }

  Future<void> _initializeCamera() async {
    if (_isInitializingCamera) {
      return;
    }
    setState(() {
      _isInitializingCamera = true;
      _cameraError = null;
    });

    CameraController? pending;
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        throw CameraException('NoCamera', 'No camera is available.');
      }
      final description = cameras.firstWhere(
        (camera) => camera.lensDirection == CameraLensDirection.back,
        orElse: () => cameras.first,
      );
      final camera = CameraController(
        description,
        ResolutionPreset.veryHigh,
        enableAudio: false,
      );
      pending = camera;
      await camera.initialize();
      await _configureCamera(camera);
      if (!mounted) {
        await camera.dispose();
        return;
      }
      final previous = _controller;
      setState(() {
        _controller = camera;
        _cameraError = null;
        _status = _session == null
            ? 'Camera ready. Start a scan.'
            : 'Camera ready. Keep scanning.';
      });
      await previous?.dispose();
    } on CameraException catch (error) {
      await pending?.dispose();
      if (!mounted) {
        return;
      }
      final message = _cameraMessage(error);
      setState(() {
        _controller = null;
        _cameraError = message;
        _status = message;
      });
    } catch (error) {
      await pending?.dispose();
      if (!mounted) {
        return;
      }
      final message = 'Could not start the camera: $error';
      setState(() {
        _controller = null;
        _cameraError = message;
        _status = message;
      });
    } finally {
      if (mounted) {
        setState(() => _isInitializingCamera = false);
      }
    }
  }

  Future<void> _configureCamera(CameraController controller) async {
    try {
      await controller.lockCaptureOrientation(DeviceOrientation.portraitUp);
    } on CameraException catch (error) {
      debugPrint('Camera orientation setup failed: ${error.code}');
    }
    try {
      await controller.setFlashMode(FlashMode.off);
    } on CameraException catch (error) {
      debugPrint('Camera flash setup failed: ${error.code}');
    }
    try {
      await controller.setFocusMode(FocusMode.auto);
    } on CameraException catch (error) {
      debugPrint('Camera focus setup failed: ${error.code}');
    }
  }

  String _cameraMessage(CameraException error) {
    switch (error.code) {
      case 'CameraAccessDenied':
      case 'CameraAccessDeniedWithoutPrompt':
        return 'Camera permission denied. Enable camera access in Settings.';
      case 'CameraAccessRestricted':
        return 'Camera access is restricted on this device.';
      case 'NoCamera':
        return error.description ?? 'No camera is available.';
      default:
        return 'Camera error: ${error.description ?? error.code}';
    }
  }

  void _evaluateTracking() {
    if (!mounted) {
      return;
    }
    final session = _session;
    final ready = _tracker.isReady;
    if (session == null) {
      if (ready != _lastSensorReady) {
        _lastSensorReady = ready;
        setState(() {});
      }
      return;
    }
    if (session.isComplete) {
      _lastSensorReady = ready;
      return;
    }
    if (!ready) {
      _lastSensorReady = false;
      const message = 'Waiting for motion sensors. Use the shutter to capture.';
      if (_status != message) {
        setState(() => _status = message);
      }
      return;
    }
    _lastSensorReady = true;

    final segment = session.segmentForYaw(_tracker.yaw, _startYaw);
    if (segment != _currentSegment) {
      _stableSince = null;
    }
    final error = session.angleErrorForSegment(
      _tracker.yaw,
      _startYaw,
      segment,
    );
    final angular = _tracker.angularSpeed;
    final now = DateTime.now();
    final hold = _statusHoldUntil != null && now.isBefore(_statusHoldUntil!);
    final covered = session.isCovered(session.passIndex, segment);
    final stable =
        !covered && error < _autoAngleRadians && angular < _maxAngularSpeed;
    if (stable) {
      _stableSince ??= now;
    } else {
      _stableSince = null;
    }
    final stableFor = _stableSince == null
        ? 0
        : now.difference(_stableSince!).inMilliseconds;
    final cooldown =
        _lastAutoAttempt == null ||
        now.difference(_lastAutoAttempt!) >= _captureCooldown;
    final canCapture =
        stable &&
        stableFor >= _stableDuration.inMilliseconds &&
        cooldown &&
        !_isCapturing &&
        (_controller?.value.isInitialized ?? false);
    final status = hold
        ? (_heldStatus ?? _status)
        : _autoStatus(session, segment, error, angular, stableFor, cooldown);

    setState(() {
      _currentSegment = segment;
      _angleError = error;
      _status = status;
    });

    if (hold) {
      return;
    }
    _statusHoldUntil = null;
    _heldStatus = null;
    if (canCapture) {
      unawaited(_capture(segment: segment, manual: false));
    }
  }

  String _autoStatus(
    CaptureSession session,
    int segment,
    double error,
    double angular,
    int stableFor,
    bool cooldown,
  ) {
    if (session.isCovered(session.passIndex, segment)) {
      return 'Angle captured. Rotate to the next segment.';
    }
    if (angular >= _maxAngularSpeed) {
      return 'Slow down and keep the object centered.';
    }
    if (error >= _autoAngleRadians) {
      return 'Rotate to the highlighted segment.';
    }
    if (stableFor < _stableDuration.inMilliseconds) {
      return 'Hold still for a moment.';
    }
    if (!cooldown) {
      return 'Ready for the next angle.';
    }
    return 'Capturing...';
  }

  Future<void> _startSession() async {
    final controller = _controller;
    if (controller == null || !controller.value.isInitialized) {
      _holdStatus('Camera is not ready yet.');
      return;
    }
    _tracker.resetYaw();
    _startYaw = _tracker.yaw;
    final session = CaptureSession();
    try {
      final store = await SessionStore.create(session);
      if (!mounted) {
        return;
      }
      setState(() {
        _session = session;
        _store = store;
        _currentSegment = 0;
        _angleError = 0;
        _stableSince = null;
        _lastAutoAttempt = null;
        _statusHoldUntil = null;
        _heldStatus = null;
        _status = 'Rotate slowly around the object.';
      });
    } catch (error) {
      _holdStatus('Could not create the session folder: $error');
    }
  }

  Future<void> _capture({required int segment, required bool manual}) async {
    final session = _session;
    final store = _store;
    final controller = _controller;
    if (session == null ||
        store == null ||
        controller == null ||
        !controller.value.isInitialized ||
        _isCapturing ||
        session.isComplete) {
      return;
    }

    _isCapturing = true;
    _lastAutoAttempt = DateTime.now();
    _holdStatus(
      manual
          ? 'Capturing photo...'
          : 'Capturing ${session.currentPassLabel.toLowerCase()} angle...',
    );

    try {
      final shot = await controller.takePicture();
      final bytes = await shot.readAsBytes();
      try {
        await File(shot.path).delete();
      } catch (error) {
        debugPrint('Could not delete temporary capture: $error');
      }
      final sharpness = await BlurDetector.laplacianVariance(bytes);
      if (sharpness < BlurDetector.minimumVariance) {
        _holdStatus('Photo is blurry. Hold still and try again.');
        return;
      }

      final passIndex = session.passIndex;
      final yawDegrees =
          session.relativeYaw(_tracker.yaw, _startYaw) * 180 / pi;
      final record = await store.savePhoto(
        passIndex: passIndex,
        segmentIndex: segment,
        bytes: bytes,
        yawDegrees: yawDegrees,
        tiltDegrees: _tracker.tiltDegrees,
        sharpness: sharpness,
      );
      session.markCaptured(record);
      final completedPass = session.passComplete;
      if (completedPass) {
        session.advancePass();
      }
      await store.writeMetadata();

      if (session.isComplete) {
        _holdStatus(
          'Scan complete. Share your photos.',
          duration: const Duration(seconds: 4),
        );
      } else if (completedPass) {
        _holdStatus(
          'Pass complete. Move to the next height.',
          duration: const Duration(seconds: 3),
        );
      } else {
        _holdStatus(
          'Captured ${record.fileName}.',
          duration: const Duration(milliseconds: 1200),
        );
      }
    } on CameraException catch (error) {
      _holdStatus(_cameraMessage(error));
    } catch (error) {
      _holdStatus('Capture failed: $error');
    } finally {
      _isCapturing = false;
      if (mounted) {
        setState(() {});
      }
    }
  }

  Future<void> _finishSession() async {
    final session = _session;
    final store = _store;
    if (session == null ||
        store == null ||
        session.isComplete ||
        _isCapturing) {
      return;
    }
    if (session.photoCount == 0) {
      _holdStatus('Capture at least one photo first.');
      return;
    }
    session.finishEarly();
    try {
      await store.writeMetadata();
    } catch (error) {
      _holdStatus('Could not save the session: $error');
      return;
    }
    _holdStatus(
      'Scan finished. Share your photos.',
      duration: const Duration(seconds: 3),
    );
  }

  Future<void> _shareSession() async {
    final store = _store;
    if (store == null || _isSharing) {
      return;
    }
    if (store.session.photoCount == 0) {
      _holdStatus('No photos to share.');
      return;
    }
    setState(() => _isSharing = true);
    try {
      await store.shareZip();
      _holdStatus('ZIP ready to share.', duration: const Duration(seconds: 2));
    } catch (error) {
      _holdStatus('Could not share the ZIP: $error');
    } finally {
      if (mounted) {
        setState(() => _isSharing = false);
      }
    }
  }

  void _resetSession() {
    if (_isCapturing || _isSharing) {
      return;
    }
    _tracker.resetYaw();
    _startYaw = 0;
    setState(() {
      _session = null;
      _store = null;
      _currentSegment = 0;
      _angleError = 0;
      _stableSince = null;
      _lastAutoAttempt = null;
      _statusHoldUntil = null;
      _heldStatus = null;
      _status = 'Camera ready. Start a scan.';
    });
  }

  void _holdStatus(
    String message, {
    Duration duration = const Duration(seconds: 2),
  }) {
    _heldStatus = message;
    _statusHoldUntil = DateTime.now().add(duration);
    if (mounted) {
      setState(() => _status = message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;
    final session = _session;
    return Scaffold(
      backgroundColor: Colors.black,
      body: Stack(
        fit: StackFit.expand,
        children: [
          if (controller != null && controller.value.isInitialized)
            _CameraLayer(controller: controller)
          else
            _CameraPlaceholder(
              error: _cameraError,
              isInitializing: _isInitializingCamera,
              onRetry: () => unawaited(_initializeCamera()),
            ),
          const _Scrim(),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
              child: Column(
                children: [
                  _TopBar(
                    status: _status,
                    hasError: _cameraError != null,
                    onRetry: () => unawaited(_initializeCamera()),
                  ),
                  const Spacer(),
                  if (session != null)
                    Center(
                      child: CoverageRing(
                        session: session,
                        currentSegment: _currentSegment,
                        revision: session.revision,
                        dimension: 178,
                      ),
                    ),
                  const Spacer(),
                  Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 560),
                      child: _buildPanel(context, session),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildPanel(BuildContext context, CaptureSession? session) {
    if (session == null) {
      return _introPanel(context);
    }
    if (session.isComplete) {
      return _completePanel(context, session);
    }
    return _activePanel(context, session);
  }

  Widget _introPanel(BuildContext context) {
    final theme = Theme.of(context);
    final canStart =
        (_controller?.value.isInitialized ?? false) && !_isInitializingCamera;
    return _panel(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Capture a full 3D scan',
            style: theme.textTheme.titleLarge?.copyWith(
              color: Colors.white,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            'Stand in one spot and rotate slowly around the object. Polyte captures 36 angles across three height passes.',
            style: theme.textTheme.bodyMedium?.copyWith(
              color: Colors.white.withValues(alpha: 0.72),
            ),
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              const _InfoChip(icon: Icons.threesixty, label: '36 angles'),
              const _InfoChip(icon: Icons.layers_outlined, label: '3 passes'),
              const _InfoChip(icon: Icons.blur_on, label: 'Blur check'),
              _InfoChip(
                icon: _tracker.isReady ? Icons.sensors : Icons.sensors_off,
                label: _tracker.isReady ? 'Motion ready' : 'Motion waiting',
              ),
            ],
          ),
          const SizedBox(height: 16),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              onPressed: canStart ? () => unawaited(_startSession()) : null,
              style: FilledButton.styleFrom(
                minimumSize: const Size.fromHeight(52),
                backgroundColor: _accent,
                foregroundColor: Colors.black,
                textStyle: const TextStyle(fontWeight: FontWeight.w700),
              ),
              icon: const Icon(Icons.play_arrow_rounded),
              label: const Text('Start scan'),
            ),
          ),
          const SizedBox(height: 10),
          Text(
            'Hold the phone upright and keep the object centered.',
            style: theme.textTheme.bodySmall?.copyWith(
              color: Colors.white.withValues(alpha: 0.52),
            ),
          ),
        ],
      ),
    );
  }

  Widget _activePanel(BuildContext context, CaptureSession session) {
    final theme = Theme.of(context);
    final angle = (_angleError * 180 / pi).toStringAsFixed(1);
    return _panel(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      session.currentPassLabel,
                      style: theme.textTheme.titleMedium?.copyWith(
                        color: Colors.white,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      session.currentPassHint,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: Colors.white.withValues(alpha: 0.62),
                      ),
                    ),
                  ],
                ),
              ),
              Text(
                '${session.photoCount} / ${CaptureSession.targetPhotos}',
                style: theme.textTheme.titleMedium?.copyWith(
                  color: _accent,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          ClipRRect(
            borderRadius: BorderRadius.circular(99),
            child: LinearProgressIndicator(
              value: session.progress,
              minHeight: 6,
              backgroundColor: Colors.white12,
              valueColor: const AlwaysStoppedAnimation<Color>(_accent),
            ),
          ),
          const SizedBox(height: 12),
          Text(
            _status,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            textAlign: TextAlign.center,
            style: theme.textTheme.bodyMedium?.copyWith(
              color: Colors.white.withValues(alpha: 0.9),
            ),
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: Column(
                  children: [
                    _Metric(label: 'Angle', value: '$angle°'),
                    const SizedBox(height: 8),
                    _Metric(
                      label: 'Tilt',
                      value: '${_tracker.tiltDegrees.toStringAsFixed(0)}°',
                    ),
                  ],
                ),
              ),
              _ShutterButton(
                isCapturing: _isCapturing,
                onPressed: _isCapturing
                    ? null
                    : () => unawaited(
                        _capture(segment: _currentSegment, manual: true),
                      ),
              ),
              Expanded(
                child: Column(
                  children: [
                    _Metric(
                      label: 'Covered',
                      value:
                          '${session.currentPassCovered}/${CaptureSession.segmentCount}',
                    ),
                    const SizedBox(height: 8),
                    _Metric(
                      label: 'Pass',
                      value:
                          '${session.passIndex + 1}/${CaptureSession.passCount}',
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: _isCapturing
                  ? null
                  : () => unawaited(_finishSession()),
              style: OutlinedButton.styleFrom(
                minimumSize: const Size.fromHeight(46),
                foregroundColor: Colors.white,
                side: BorderSide(color: Colors.white.withValues(alpha: 0.3)),
              ),
              icon: const Icon(Icons.flag_outlined),
              label: const Text('Finish and share'),
            ),
          ),
        ],
      ),
    );
  }

  Widget _completePanel(BuildContext context, CaptureSession session) {
    final theme = Theme.of(context);
    return _panel(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.check_circle_rounded, color: _accent, size: 42),
          const SizedBox(height: 8),
          Text(
            'Scan complete',
            style: theme.textTheme.titleLarge?.copyWith(
              color: Colors.white,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            '${session.photoCount} photos captured. Share the ZIP and process it on your computer.',
            textAlign: TextAlign.center,
            style: theme.textTheme.bodyMedium?.copyWith(
              color: Colors.white.withValues(alpha: 0.72),
            ),
          ),
          const SizedBox(height: 16),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              onPressed: _isSharing || session.photoCount == 0
                  ? null
                  : () => unawaited(_shareSession()),
              style: FilledButton.styleFrom(
                minimumSize: const Size.fromHeight(52),
                backgroundColor: _accent,
                foregroundColor: Colors.black,
                textStyle: const TextStyle(fontWeight: FontWeight.w700),
              ),
              icon: _isSharing
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: Colors.black,
                      ),
                    )
                  : const Icon(Icons.ios_share_rounded),
              label: Text(
                _isSharing ? 'Preparing ZIP...' : 'Share session ZIP',
              ),
            ),
          ),
          const SizedBox(height: 6),
          TextButton.icon(
            onPressed: _isSharing ? null : _resetSession,
            style: TextButton.styleFrom(foregroundColor: Colors.white70),
            icon: const Icon(Icons.refresh_rounded),
            label: const Text('Start a new scan'),
          ),
        ],
      ),
    );
  }

  Widget _panel({required Widget child}) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.black.withValues(alpha: 0.72),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
      ),
      child: child,
    );
  }
}

class _CameraLayer extends StatelessWidget {
  const _CameraLayer({required this.controller});

  final CameraController controller;

  @override
  Widget build(BuildContext context) {
    final size = controller.value.previewSize;
    var width = (size?.width ?? 1920).toDouble();
    var height = (size?.height ?? 1080).toDouble();
    if (width <= 0 || height <= 0) {
      width = 1080;
      height = 1920;
    }
    if (width > height) {
      final value = width;
      width = height;
      height = value;
    }
    return ClipRect(
      child: FittedBox(
        fit: BoxFit.cover,
        child: SizedBox(
          width: width,
          height: height,
          child: CameraPreview(controller),
        ),
      ),
    );
  }
}

class _CameraPlaceholder extends StatelessWidget {
  const _CameraPlaceholder({
    required this.error,
    required this.isInitializing,
    required this.onRetry,
  });

  final String? error;
  final bool isInitializing;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: Colors.black,
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (isInitializing && error == null)
                const CircularProgressIndicator(color: _accent)
              else
                const Icon(
                  Icons.camera_alt_outlined,
                  color: Colors.white54,
                  size: 48,
                ),
              const SizedBox(height: 16),
              Text(
                error ??
                    (isInitializing
                        ? 'Starting camera...'
                        : 'Camera unavailable'),
                textAlign: TextAlign.center,
                style: const TextStyle(color: Colors.white70, fontSize: 15),
              ),
              if (error != null) ...[
                const SizedBox(height: 14),
                OutlinedButton.icon(
                  onPressed: onRetry,
                  icon: const Icon(Icons.refresh),
                  label: const Text('Retry camera'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _Scrim extends StatelessWidget {
  const _Scrim();

  @override
  Widget build(BuildContext context) {
    return const IgnorePointer(
      child: DecoratedBox(
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [Color(0xCC000000), Color(0x00000000), Color(0xD9000000)],
            stops: [0, 0.38, 1],
          ),
        ),
        child: SizedBox.expand(),
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({
    required this.status,
    required this.hasError,
    required this.onRetry,
  });

  final String status;
  final bool hasError;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          width: 38,
          height: 38,
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(12),
          ),
          child: const Icon(Icons.view_in_ar_rounded, color: _accent, size: 22),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Polyte Capture',
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 0.2,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                status,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  color: Colors.white.withValues(alpha: 0.68),
                  fontSize: 12,
                ),
              ),
            ],
          ),
        ),
        if (hasError)
          IconButton(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh),
            color: Colors.white70,
          ),
      ],
    );
  }
}

class _InfoChip extends StatelessWidget {
  const _InfoChip({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: _accent),
          const SizedBox(width: 5),
          Text(
            label,
            style: Theme.of(context).textTheme.labelMedium
                ?.copyWith(color: Colors.white.withValues(alpha: 0.86)),
          ),
        ],
      ),
    );
  }
}

class _Metric extends StatelessWidget {
  const _Metric({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          value,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 16,
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 2),
        Text(
          label,
          style: TextStyle(
            color: Colors.white.withValues(alpha: 0.55),
            fontSize: 11,
            letterSpacing: 0.4,
          ),
        ),
      ],
    );
  }
}

class _ShutterButton extends StatelessWidget {
  const _ShutterButton({required this.isCapturing, required this.onPressed});

  final bool isCapturing;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 78,
      height: 78,
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        border: Border.all(
          color: Colors.white.withValues(alpha: 0.8),
          width: 3,
        ),
      ),
      child: FilledButton(
        onPressed: onPressed,
        style: FilledButton.styleFrom(
          shape: const CircleBorder(),
          padding: EdgeInsets.zero,
          backgroundColor: Colors.white,
          foregroundColor: Colors.black,
          disabledBackgroundColor: Colors.white.withValues(alpha: 0.4),
        ),
        child: isCapturing
            ? const SizedBox(
                width: 24,
                height: 24,
                child: CircularProgressIndicator(
                  strokeWidth: 2.5,
                  color: Colors.black,
                ),
              )
            : const Icon(Icons.camera_alt_rounded, size: 30),
      ),
    );
  }
}
