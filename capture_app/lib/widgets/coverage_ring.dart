import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../models/capture_session.dart';

class CoverageRing extends StatelessWidget {
  const CoverageRing({
    super.key,
    required this.session,
    required this.currentSegment,
    required this.revision,
    this.dimension = 190,
  });

  final CaptureSession session;
  final int currentSegment;
  final int revision;
  final double dimension;

  @override
  Widget build(BuildContext context) {
    final title = session.isComplete
        ? 'DONE'
        : 'PASS ${session.passIndex + 1}/${CaptureSession.passCount}';
    final subtitle = session.isComplete
        ? '${session.photoCount} photos'
        : '${session.currentPassCovered}/${CaptureSession.segmentCount}';
    return SizedBox.square(
      dimension: dimension,
      child: Stack(
        alignment: Alignment.center,
        children: [
          CustomPaint(
            size: Size.square(dimension),
            painter: _CoveragePainter(
              session: session,
              currentSegment: currentSegment,
              revision: revision,
            ),
          ),
          Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                title,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 1.4,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                subtitle,
                style: TextStyle(
                  color: Colors.white.withValues(alpha: 0.72),
                  fontSize: 12,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _CoveragePainter extends CustomPainter {
  _CoveragePainter({
    required this.session,
    required this.currentSegment,
    required this.revision,
  });

  final CaptureSession session;
  final int currentSegment;
  final int revision;

  @override
  void paint(Canvas canvas, Size size) {
    final center = size.center(Offset.zero);
    final outerRadius = size.shortestSide / 2 - 10;
    const ringSpacing = 13.0;
    const strokeWidth = 7.0;
    const gap = 0.045;
    final sweep = CaptureSession.segmentAngle;

    for (var pass = 0; pass < CaptureSession.passCount; pass++) {
      final radius = outerRadius - pass * ringSpacing;
      final rect = Rect.fromCircle(center: center, radius: radius);
      final isActivePass = pass == session.passIndex;
      for (var segment = 0; segment < CaptureSession.segmentCount; segment++) {
        final covered = session.isCovered(pass, segment);
        final isCurrent = isActivePass && segment == currentSegment;
        final color = covered
            ? const Color(0xFF3DDC97)
            : isCurrent
            ? const Color(0xFFFFC857)
            : isActivePass
            ? Colors.white.withValues(alpha: 0.26)
            : Colors.white.withValues(alpha: 0.10);
        final paint = Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = strokeWidth
          ..strokeCap = StrokeCap.round
          ..color = color;
        final start = -pi / 2 + segment * sweep + gap / 2;
        canvas.drawArc(rect, start, sweep - gap, false, paint);
      }
    }
  }

  @override
  bool shouldRepaint(_CoveragePainter oldDelegate) {
    return oldDelegate.revision != revision ||
        oldDelegate.currentSegment != currentSegment ||
        oldDelegate.session.passIndex != session.passIndex;
  }
}
