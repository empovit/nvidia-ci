"""Focused tests for precompiled driver-image filtering."""

import unittest
from unittest.mock import patch

from gpu_operator_versions import check_driver_images


class CheckDriverImagesTests(unittest.TestCase):
    def test_check_errors_are_not_treated_as_unavailable(self):
        """A lookup failure must propagate instead of filtering the version."""
        with patch.object(check_driver_images, 'check_driver_availability',
                          side_effect=ValueError('registry unavailable')):
            with self.assertRaisesRegex(ValueError, 'registry unavailable'):
                check_driver_images.check_ocp_version('4.22', '4.22.15', 'amd64', '/auth')

    def test_filter_removes_only_unavailable_versions(self):
        state = {
            'diffs': {'ocp': {'4.21': '4.21.9', '4.22': '4.22.15'}},
            'final_versions': {'ocp': {'4.21': '4.21.9', '4.22': '4.22.15'}},
        }
        filtered = check_driver_images.filter_version_state(state, {'4.22'})
        self.assertEqual(filtered['diffs']['ocp'], {'4.21': '4.21.9'})
        self.assertEqual(filtered['final_versions']['ocp'], {'4.21': '4.21.9'})


if __name__ == '__main__':
    unittest.main()
