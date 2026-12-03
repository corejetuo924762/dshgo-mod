// Deliberate-failure demonstration for issue #38, removed again in the next
// commit. Passes alone, fails inside a bundle because the file before it left
// demoWrites set. It is not in test/bundle_solo.txt, so the shard must go red.

import 'package:flutter_test/flutter_test.dart';

import 'demo_state.dart';

void main() {
  test('a fresh process starts from zero', () {
    expect(demoWrites, 0);
  });
}
