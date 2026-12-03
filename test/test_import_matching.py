import unittest
from unittest.mock import MagicMock, patch
import os
import tempfile
import shutil

from sentinel_import import MediaImporter


class TestImportMatching(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, {
            "DOWNLOADS_PATH": "/tmp/test_downloads",
            "TMDB_API_KEY": "fake_tmdb_key",
            "RADARR_API_KEY": "fake_radarr_key",
            "RADARR_URL": "http://127.0.0.1:7878",
            "SONARR_API_KEY": "fake_sonarr_key",
            "SONARR_URL": "http://127.0.0.1:8989",
            "_SEERRSENTINEL_INTERNAL": "1",
        }):
            self.importer = MediaImporter()

    def test_title_matches_legitimate(self):
        # Normal movie matching
        self.assertTrue(self.importer.title_matches("Green Book", "Green.Book.2018.MULTi.1080p.mkv"))
        self.assertTrue(self.importer.title_matches("Green Book", "Green Book (2018)"))
        self.assertTrue(self.importer.title_matches("Green Book : Sur les routes du Sud", "Green Book Sur les routes du Sud (2018).mkv"))

    def test_title_matches_preserves_sequel_numbers(self):
        self.assertFalse(self.importer.title_matches("Camp Rock 2", "Camp Rock (2008) MULTi [1080p] BluRay x264-PopHD.mkv"))
        self.assertTrue(self.importer.title_matches("Camp Rock 2: The Final Jam", "Camp Rock 2 The Final Jam (2010) MULTi [1080p] BluRay x264-PopHD.mkv"))
        self.assertTrue(self.importer.title_matches("Camp Rock 2", "Camp Rock 2 The Final Jam (2010) MULTi [1080p] BluRay x264-PopHD.mkv"))

    def test_title_matches_blocks_year_only(self):
        # A single 4-digit release year token must NEVER match another film released in the same year
        self.assertFalse(self.importer.title_matches("2018", "Avengers - Infinity War (2018) WEBDL-1080p.mkv"))
        self.assertFalse(self.importer.title_matches("2008", "The Dark Knight (2008) 1080p.mkv"))

    def test_clean_candidate_titles_filters_japanese_and_year_only(self):
        raw_titles = {
            "Green Book : Sur les routes du Sud",
            "Green Book",
            "グリーンブック：2018",
            "グリーンブック",
            "Ceļvedis",
            "2018",
            "الكتاب الأخضر",
            "Зелёная книга",
        }
        cleaned = self.importer.clean_candidate_titles(raw_titles, "Green Book : Sur les routes du Sud", 2018)

        # Latin titles should remain
        self.assertIn("Green Book", cleaned)
        self.assertIn("Green Book : Sur les routes du Sud", cleaned)
        self.assertIn("Ceļvedis", cleaned)

        # Purely non-Latin titles or year-only tokens must be rejected
        self.assertNotIn("グリーンブック：2018", cleaned)
        self.assertNotIn("グリーンブック", cleaned)
        self.assertNotIn("2018", cleaned)
        self.assertNotIn("الكتاب الأخضر", cleaned)
        self.assertNotIn("Зелёная книга", cleaned)

    def test_clean_candidate_titles_preserves_numeric_movie(self):
        # Movie whose official title is numeric (e.g. 1917)
        raw_titles = {"1917", "1917 (2019)"}
        cleaned = self.importer.clean_candidate_titles(raw_titles, "1917", 2019)
        self.assertIn("1917", cleaned)

    def test_is_already_imported_in_library(self):
        library_inodes = {12345, 67890}
        
        # Mock file check
        with patch("os.path.isfile", return_value=True), \
             patch("os.stat") as mock_stat:
            mock_stat.return_value.st_ino = 12345
            self.assertTrue(self.importer.is_already_imported_in_library("/downloads/transmission/movie.mkv", library_inodes))

            mock_stat.return_value.st_ino = 99999
            self.assertFalse(self.importer.is_already_imported_in_library("/downloads/transmission/movie.mkv", library_inodes))

    def test_is_already_imported_in_library_ignores_dest_dir(self):
        library_inodes = {12345}
        
        # If the inode is already in dest_dir (meaning it's part of the media being scanned),
        # it should not be considered "imported elsewhere"
        with patch("os.path.isfile", return_value=True), \
             patch("os.path.exists", return_value=True), \
             patch("os.walk", return_value=[("/dest", [], ["file.mkv"])]), \
             patch("os.stat") as mock_stat:
            mock_stat.return_value.st_ino = 12345
            self.assertFalse(self.importer.is_already_imported_in_library(
                "/downloads/transmission/movie.mkv",
                library_inodes,
                dest_dir="/dest"
            ))

    @patch("requests.get")
    def test_get_library_root_folders_dynamic(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"path": "/custom/movies"}, {"path": "/custom/tv"}]
        mock_get.return_value = mock_resp

        roots = self.importer.get_library_root_folders()
        self.assertIn(os.path.realpath("/custom/movies"), roots)
        self.assertIn(os.path.realpath("/custom/tv"), roots)


if __name__ == "__main__":
    unittest.main()
