# RoleLens AI five-minute demo

The run of show totals 5:00. Complete the [recording preflight](DEMO_RECORDING.md) off-camera. Use the disposable-profile dashboard at `http://localhost:3001` for the interactive walkthrough. The same search is used before and after a saved change so the effect of the constraint is visible.

## 1. Introduce the problem · 0:00–0:25

- **Screen** Overview at the top of the page.
- **Action** Start with the app title and leave the cursor still during the opening.
- **Say** “Keyword search can find listings that mention Python while overlooking whether they fit a candidate’s skills or mandatory requirements. I built RoleLens AI to combine text and semantic search, apply a saved candidate profile, and show the evidence behind each recommendation.”
- **Verify** The RoleLens AI title and workspace are visible.

## 2. Orient the viewer · 0:25–0:55

- **Screen** Overview, with the sidebar and **System status** visible.
- **Action** Point to the FastAPI and PostgreSQL status indicators and the four workspace links.
- **Say** “Next.js serves the dashboard and its server routes. FastAPI runs retrieval and profile operations, and PostgreSQL stores jobs, pgvector embeddings, and preference history. Docker Compose runs all three services locally.”
- **Verify** The backend reads **Connected**, the database reads **Healthy**, and the sidebar shows Job Recommendations, Candidate Profile, Career Assistant, and Evaluation / Insights.

## 3. Search and explain · 0:55–1:50

- **Screen** Job Recommendations.
- **Action** Enter `Find Python backend internships.` and leave **Result limit** at `5`. Click **Search jobs**. Expand **View match explanation** on a returned job and scroll to the score breakdown and mandatory constraints.
- **Say** “This search reads fictional listings from the synthetic PostgreSQL catalog. My saved internship requirement filters both retrieval channels before either can fill its candidate list. The result explains which required skills match, which are absent from the profile, and how retrieval, skills, and role alignment contributed to its ordering.”
- **Verify** Five synthetic internship results appear. The selected card displays matched skills, ranking components, and a satisfied employment requirement. Use the actual visible title and score in the take.

## 4. Save a profile change and see its effect · 1:50–3:15

- **Screen** Candidate Profile, then Job Recommendations, then Candidate Profile again.
- **Action** Point out saved technical skills and **Required employment types**. Click **Edit Profile**, enter `RoleLens Demo City` under **Allowed locations**, click its **Add** button, and click **Save Changes**. Scroll to **Preference History**. Return to Job Recommendations and submit the same query. Return to Candidate Profile, click **Edit Profile**, remove the `RoleLens Demo City` tag using its × button, and click **Save Changes** before moving to Career Assistant.
- **Say** “This is a disposable fictional profile. I’m adding an allowed location that the catalog deliberately lacks. The saved change appears in history, and the same search now returns zero jobs. I’ll remove that test location so the next guided search can return internships again.”
- **Verify** The UI confirms the save and records the allowed-location change. The repeated search displays **No recommendations found**. Removing the location saves a second change while the internship requirement stays selected.

## 5. Use Guided Mode · 3:15–3:55

- **Screen** Career Assistant.
- **Action** Click **Show My Profile** and wait for the profile response. Click **Find Matching Jobs**, enter `Find Python backend internships.`, and click **Search jobs**. Click **Explain a Recommendation**, then click **Explain this match** on the focused result card.
- **Say** “Guided Mode uses the same profile and search services, and it shows evidence already returned by the ranker. A separate LangGraph conversation path has validated tools and PostgreSQL checkpoints. Its tests use mocked model responses. Live provider calls are disabled in this demo.”
- **Verify** The timeline shows the saved profile, five eligible results, and an explanation for the chosen job. The AI Conversation Mode panel says live conversations require a configured provider.

## 6. Read the evaluation · 3:55–4:40

- **Screen** Evaluation / Insights, with the comparison table and failure analysis visible.
- **Action** Point to the three retrieval rows, the nDCG column, and the p50 column. Scroll just far enough to show the provisional-label notice or a failure example.
- **Say** “Keyword search matches indexed terms and semantic search compares local embeddings. Hybrid combines their rank positions. Across the 24 covered queries, mean nDCG at five was 0.808 for keyword, 0.821 for semantic, and 0.852 for hybrid. The stored warm median was about 5 milliseconds for keyword and 42 for hybrid. Hybrid still lost on some queries. Four of 28 queries had no relevant listing in the corpus, and all 316 provisional judgments need independent human review.”
- **Verify** Those scores and timing figures match the stored benchmark. The page displays 28 evaluated queries, four coverage gaps, and its provisional-label notice. The separate 80.70 ms median in release QA measured the full personalized HTTP endpoint.

## 7. Close with the engineering takeaway · 4:40–5:00

- **Screen** Stay on the comparison or failure analysis.
- **Action** Stop scrolling and finish with the takeaway while the evaluation remains visible.
- **Say** “The engineering challenge was combining two retrieval systems while enforcing eligibility and explaining the result. I verified search quality and constraint behavior. The app is ready for a local demo. Public deployment still needs authentication, per-user access controls, safer database privileges, and image security remediation.”
- **Verify** End on the actual interface with no terminal, account details, or public deployment claim. [Release-readiness evidence](RELEASE_READINESS.md)
