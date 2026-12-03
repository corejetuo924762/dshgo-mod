// Deliberate-failure demonstration for issue #38, removed again in the next
// commit. On its own this file passes; the file after it in the bundle does not.

import 'package:flutter_test/flutter_test.dart';

import 'demo_state.dart';

void main() {
  test('a bundle is one process', () {
    demoWrites = 1;
  });
}
