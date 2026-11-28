BEGIN;

-- 1. Add active status to departments.
ALTER TABLE departments
ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true;

-- 2. Rename existing departments while preserving their IDs.
UPDATE departments
SET name = 'School of Biosciences',
    code = 'BIOSCIENCES',
    description = 'Biological sciences, biotechnology and bioinformatics.'
WHERE code = 'BIO';

UPDATE departments
SET name = 'School of Engineering',
    code = 'ENGINEERING',
    description = 'Engineering, computing, artificial intelligence, electronics and related disciplines.'
WHERE code = 'CSE';

-- Move ECE users to the Engineering school before removing the duplicate.
UPDATE users
SET department_id = (
    SELECT department_id FROM departments WHERE code = 'ENGINEERING'
)
WHERE department_id = (
    SELECT department_id FROM departments WHERE code = 'ECE'
);

DELETE FROM departments WHERE code = 'ECE';

UPDATE departments
SET name = 'School of Arts, Humanities and Social Sciences',
    code = 'AHSS',
    description = 'Humanities, social sciences, economics, psychology and public policy.'
WHERE code = 'HUM';

UPDATE departments
SET name = 'School of Mathematics and Natural Sciences',
    code = 'MNS',
    description = 'Mathematics, physics, chemistry and natural sciences.'
WHERE code = 'MAT';

-- Keep Environmental Sciences as a legacy department.
-- Existing users remain assigned, but it will not appear in the school selector.
UPDATE departments
SET is_active = false
WHERE code = 'ENV';

-- 3. Add the two missing official schools.
INSERT INTO departments (name, code, description)
VALUES
(
    'School of Management Sciences',
    'MANAGEMENT',
    'Management, commerce, business administration and related disciplines.'
),
(
    'School of Law, Governance and Public Policy',
    'LAW',
    'Law, governance, corporate law and public policy.'
)
ON CONFLICT (code) DO UPDATE
SET name = EXCLUDED.name,
    description = EXCLUDED.description,
    is_active = true;

-- 4. Create the programmes table.
CREATE TABLE IF NOT EXISTS programmes (
    programme_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    department_id UUID NOT NULL
        REFERENCES departments(department_id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    level VARCHAR(30),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (department_id, name)
);

CREATE INDEX IF NOT EXISTS idx_programmes_department
ON programmes(department_id);

-- 5. Add optional programme selection to user profiles.
ALTER TABLE users
ADD COLUMN IF NOT EXISTS programme_id UUID
REFERENCES programmes(programme_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_users_programme
ON users(programme_id);

-- 6. Seed programmes listed in Chanakya University's catalogue.
INSERT INTO programmes (department_id, name, level)
SELECT d.department_id, p.name, p.level
FROM (
    VALUES
    ('AHSS', 'Integrated Masters in Human Sciences', 'Integrated'),
    ('AHSS', 'M.A. Sanskrit Studies', 'Postgraduate'),
    ('AHSS', 'M.A. Economics', 'Postgraduate'),
    ('AHSS', 'M.Sc. Psychology', 'Postgraduate'),
    ('AHSS', 'B.A. Political Science and International Relations', 'Undergraduate'),
    ('AHSS', 'B.A. (Hons.) Economics', 'Undergraduate'),
    ('AHSS', 'B.Sc. (Hons.) Psychology', 'Undergraduate'),
    ('AHSS', 'Master of Social Work (MSW)', 'Postgraduate'),
    ('AHSS', 'Civil Services Examination Preparation Training Programme', 'Certificate'),
    ('AHSS', 'Two-Years M.A. (Public Policy)', 'Postgraduate'),
    ('AHSS', 'Post Graduate Diploma in Social Sciences (CFSS)', 'Diploma'),

    ('MANAGEMENT', 'B. Com. Honours', 'Undergraduate'),
    ('MANAGEMENT', 'Bachelor of Business Administration (B.B.A. Honours)', 'Undergraduate'),
    ('MANAGEMENT', 'Master of Business Administration (M.B.A.)', 'Postgraduate'),

    ('MNS', 'B.Sc. Hons. Physics', 'Undergraduate'),
    ('MNS', 'B.Sc. Hons. Mathematics', 'Undergraduate'),
    ('MNS', 'B.Sc. Hons. Data Science', 'Undergraduate'),
    ('MNS', 'M.Sc. Data Science', 'Postgraduate'),
    ('MNS', 'B.Sc. Hons. Chemistry', 'Undergraduate'),

    ('LAW', '5-years B.A., LL.B. (Hons.)', 'Integrated'),
    ('LAW', '5-years B.B.A., LL.B. (Hons.)', 'Integrated'),
    ('LAW', 'One-Year LL.M. (Corporate and Commercial Laws)', 'Postgraduate'),

    ('BIOSCIENCES', 'B.Tech. in Biotechnology & Bioengineering', 'Undergraduate'),
    ('BIOSCIENCES', 'B.Sc. Hons. Biotechnology', 'Undergraduate'),
    ('BIOSCIENCES', 'M.Sc. Bioinformatics and Biotechnology', 'Postgraduate'),

    ('ENGINEERING', 'B.Tech. in Computer Science & Engineering', 'Undergraduate'),
    ('ENGINEERING', 'B.Tech. in Computer Science & Artificial Intelligence', 'Undergraduate'),
    ('ENGINEERING', 'B.Tech. in Electronics & Communication Engineering', 'Undergraduate'),
    ('ENGINEERING', 'B.Tech. in Robotics & Automation', 'Undergraduate'),
    ('ENGINEERING', 'B.Tech. in Electronics Engineering (VLSI & Embedded Systems)', 'Undergraduate'),
    ('ENGINEERING', 'B.Tech. in Electrical Engineering & Computer Science', 'Undergraduate'),
    ('ENGINEERING', 'B.Tech. in Mechanical & Aerospace Engineering', 'Undergraduate'),
    ('ENGINEERING', 'B.Tech. in Civil Engineering', 'Undergraduate'),
    ('ENGINEERING', 'BCA (Hons.) – Data Science / Cyber Security', 'Undergraduate'),
    ('ENGINEERING', 'Master of Computer Applications (M.C.A.)', 'Postgraduate'),
    ('ENGINEERING', 'M.Tech. Aerospace Engineering', 'Postgraduate'),
    ('ENGINEERING', 'M.Tech. Geoinformatics', 'Postgraduate')
) AS p(code, name, level)
JOIN departments d ON d.code = p.code
ON CONFLICT (department_id, name) DO NOTHING;

COMMIT;
