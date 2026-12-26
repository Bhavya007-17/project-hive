#include <unity.h>

#include "rules.h"

void setUp() {}
void tearDown() {}

void test_after_200_ms_it_is_still_fine() { TEST_ASSERT_FALSE(rules::command_too_old(1200, 1000)); }
void test_one_more_ms_is_too_old() { TEST_ASSERT_TRUE(rules::command_too_old(1201, 1000)); }
void test_the_counter_may_start_again() {
  TEST_ASSERT_FALSE(rules::command_too_old(100, 0xFFFFFFF0));
  TEST_ASSERT_TRUE(rules::command_too_old(200, 0xFFFFFFF0));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_after_200_ms_it_is_still_fine);
  RUN_TEST(test_one_more_ms_is_too_old);
  RUN_TEST(test_the_counter_may_start_again);
  return UNITY_END();
}
