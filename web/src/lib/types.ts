export interface CatalogFacets {
  programs: string[];
  branches: string[];
  semesters: number[];
  years: number[];
  sessions: string[];
  exam_types: string[];
}

export interface CatalogCourseSummary {
  course_id: string;
  subject_slug: string;
  course_name: string;
  program: string;
  branches: string[];
  semesters: number[];
  course_codes: string[];
  years: number[];
  paper_count: number;
  question_count: number;
  has_syllabus: boolean;
  high_weightage_units: number[];
  repeated_cluster_count: number;
  topics: string[];
}

export interface CatalogIndex {
  generated_at: string;
  total_papers: number;
  total_courses: number;
  total_questions: number;
  facets: CatalogFacets;
  courses: CatalogCourseSummary[];
}

export interface SyllabusUnit {
  unit_number: number;
  title: string;
  hours: number | null;
  topics: string[];
  raw_text: string;
}

export interface UnitStat {
  unit_number: number;
  unit_title: string;
  total_marks: number;
  marks_share_pct: number;
  question_count: number;
  papers_appeared: number;
  papers_appeared_pct: number;
  weightage_tier: "High" | "Medium" | "Standard";
}

export interface RepeatedCluster {
  cluster_id: string;
  representative_text: string;
  repeat_count: number;
  years: number[];
  unit_number: number | null;
  topic: string | null;
  question_ids: string[];
}

export interface PaperRecord {
  paper_id: string;
  ftp_path: string;
  course_code: string | null;
  course_name: string;
  program: string;
  branch: string;
  semester: number | null;
  exam_type: string;
  session: string;
  year: number | null;
  max_marks: number | null;
  duration: string | null;
  pdf_url: string;
  asset_filename?: string;
  pages: number;
  chars_per_page: number;
  low_confidence: boolean;
  full_text_excerpt: string;
  question_count: number;
}

export interface ExtractedQuestion {
  question_id: string;
  paper_id: string;
  course_id: string;
  year: number | null;
  session: string;
  exam_type: string;
  page_number: number;
  label: string;
  text: string;
  marks: number | null;
  unit_number: number | null;
  unit_title: string | null;
  topic: string | null;
  topic_score: number;
  weightage_tier: "High" | "Medium" | "Standard";
  repeat_cluster_id: string | null;
  repeat_count: number;
  repeat_years: number[];
}

export interface CourseDetail extends CatalogCourseSummary {
  syllabus: {
    course_slug: string;
    course_code: string | null;
    course_name: string;
    source_file: string;
    units: SyllabusUnit[];
  } | null;
  unit_stats: UnitStat[];
  repeated_clusters: RepeatedCluster[];
  papers: PaperRecord[];
  questions: ExtractedQuestion[];
}

export interface FtpStatusFeed {
  checked_at: string;
  accessible: boolean;
  host: string;
  error: string | null;
  remote_count: number;
  changed: boolean;
  added_count: number;
  modified_count: number;
  removed_count: number;
  diff_hash: string;
  new_files_sample: string[];
}
