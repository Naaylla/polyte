import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:image/image.dart' as image_library;

class BlurDetector {
  static const double minimumVariance = 55;

  static Future<double> laplacianVariance(Uint8List bytes) {
    return compute(_laplacianVariance, bytes);
  }

  static double laplacianVarianceFromBytes(Uint8List bytes) {
    return _laplacianVariance(bytes);
  }
}

double _laplacianVariance(Uint8List bytes) {
  final decoded = image_library.decodeImage(bytes);
  if (decoded == null) {
    return 0;
  }
  final oriented = image_library.bakeOrientation(decoded);
  final grayscale = image_library.grayscale(oriented);
  final resized = grayscale.width > 512
      ? image_library.copyResize(
          grayscale,
          width: 512,
          interpolation: image_library.Interpolation.average,
        )
      : grayscale;

  final width = resized.width;
  final height = resized.height;
  if (width < 3 || height < 3) {
    return 0;
  }

  var sum = 0.0;
  var sumOfSquares = 0.0;
  var count = 0;
  for (var y = 1; y < height - 1; y++) {
    for (var x = 1; x < width - 1; x++) {
      final center = resized.getPixel(x, y).r.toDouble();
      final left = resized.getPixel(x - 1, y).r.toDouble();
      final right = resized.getPixel(x + 1, y).r.toDouble();
      final top = resized.getPixel(x, y - 1).r.toDouble();
      final bottom = resized.getPixel(x, y + 1).r.toDouble();
      final value = left + right + top + bottom - 4 * center;
      sum += value;
      sumOfSquares += value * value;
      count++;
    }
  }

  if (count == 0) {
    return 0;
  }
  final mean = sum / count;
  final variance = sumOfSquares / count - mean * mean;
  return max(0, variance);
}
