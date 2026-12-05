import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:image/image.dart' as image_library;
import 'package:polyte_capture/services/blur_detector.dart';

void main() {
  test('accepts a sharp checkerboard image', () {
    final image = image_library.Image(width: 64, height: 64);
    for (var y = 0; y < image.height; y++) {
      for (var x = 0; x < image.width; x++) {
        final value = ((x ~/ 4 + y ~/ 4) % 2 == 0) ? 255 : 0;
        image.setPixelRgb(x, y, value, value, value);
      }
    }
    final bytes = image_library.encodePng(image);
    final variance = BlurDetector.laplacianVarianceFromBytes(bytes);
    expect(variance, greaterThan(BlurDetector.minimumVariance));
  });

  test('rejects a flat image', () {
    final image = image_library.Image(width: 64, height: 64);
    for (var y = 0; y < image.height; y++) {
      for (var x = 0; x < image.width; x++) {
        image.setPixelRgb(x, y, 128, 128, 128);
      }
    }
    final bytes = image_library.encodePng(image);
    final variance = BlurDetector.laplacianVarianceFromBytes(bytes);
    expect(variance, lessThan(BlurDetector.minimumVariance));
  });

  test('returns zero for invalid image bytes', () {
    final variance = BlurDetector.laplacianVarianceFromBytes(
      Uint8List.fromList([1, 2, 3, 4]),
    );
    expect(variance, 0);
  });
}
