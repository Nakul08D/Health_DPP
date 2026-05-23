---
name: Epic Definition
about: Template for defining epics
title: "[EPIC] "
labels: epic
type: Epic
assignees: ''
---

## Epic Information

| Field | Value |
|---|---|
| **Epic Name** | [Name of the epic] |
| **Product Line** | [Which product line does this belong to?] |
| **Priority** | [Critical] |
| **Strategic Theme** | [Which strategic initiative does this support?] |
| **Product Owner** | [Name] |
| **Business Sponsor** | [Executive Sponsor Name] |
| **Target Quarter/Release** | [Q1 2024, etc.] |
| **Date Created** | [MM/DD/YYYY] |

## Executive Summary

Provide a 3-5 sentence summary of what this epic is, why it matters, and what success looks like. This should be understandable by executives and stakeholders who need the big picture without diving into details.

## Business Problem & Opportunity

### The Problem

What business problem are we solving? What pain points exist today? What's the cost of NOT doing this?

### The Opportunity

What opportunity does this create? What will we be able to do that we can't do today? How does this advance our strategic goals?

## Target Users & Stakeholders

### Primary Users and Roles

Who will directly use this capability? What are their roles, responsibilities, and current pain points?

### Secondary Users & Stakeholders

Who else is impacted? Who has a vested interest in this capability?

### User Volume & Usage

- Number of users: [X users per role]
- Expected frequency: [daily, weekly, monthly volume]
- Peak usage periods: [when will usage spike?]

## Workflow Diagrams

Attach or embed visual representations of the key workflows. Use process flow diagrams, swimlane diagrams, or system interaction diagrams to show how users and systems interact.

**Recommended Diagram Types:**

- Process Flow Diagram: Shows the step-by-step flow of a single workflow (recommended)
- Swimlane Diagram: Shows multiple roles/systems and how they interact
- System Context Diagram: Shows how this feature integrates with other systems
- User Journey Map: Shows the user experience across touchpoints

*[INSERT DIAGRAMS HERE - Use Visio, Lucidchart, draw.io, Miro, or other diagramming tools]*

## Business Goals & Success Metrics

### Primary Business Goals

- [Example: Reduce claims processing time by 40%]
- [Example: Decrease manual intervention by 60%]
- [Example: Improve member satisfaction scores by 15 points]

### Key Performance Indicators (KPIs)

How will we measure success? What are the specific, measurable outcomes?

| Metric | Baseline | Target | Timeframe |
|---|---|---|---|
| [Metric name] | [Current state] | [Goal] | [When measured] |

### Strategic Alignment

How does this epic align with our company strategy and priorities? Which strategic initiatives does this support?

## High-Level Scope

### Core Capabilities (Must Have)

What are the essential capabilities this epic must deliver? Think in terms of major functional areas, not detailed features.

- [Example: Claim intake and data validation]
- [Example: Auto-adjudication rules engine]
- [Example: Manual claim review and adjustment]
- [Example: Payment processing and posting]

### Enhanced Capabilities (Nice to Have)

What additional capabilities would add value but aren't critical for MVP?

- [Example: Advanced analytics and reporting dashboard]
- [Example: Predictive fraud detection]

### Out of Scope

What is explicitly NOT included in this epic?

- [Example: Provider portal integration - planned for Phase 2]
- [Example: Member self-service claims status - separate initiative]

## Key User Workflows

Describe the major end-to-end workflows users will follow. Focus on the happy path and critical variations.

### Workflow 1: [Name of Workflow]

1. [Step 1 - high level]
2. [Step 2 - high level]
3. [Step 3 - high level]

### Workflow 2: [Name of Workflow]

1. [Step 1 - high level]
2. [Step 2 - high level]

## Business Rules & Requirements

What are the key business rules, policies, or requirements that govern this capability? Focus on the rules that define how the system should behave.

- [Example: Claims must be adjudicated within 30 days of receipt]
- [Example: High-dollar claims over $50,000 require dual approval]
- [Example: All claim decisions must be documented with a rationale]

## Edge Cases & Exception Handling

What are the critical edge cases, exceptions, or error scenarios that must be handled? How should the system behave when things don't go according to the happy path?

### Data Quality Issues

- [Example: Claim submitted with missing required fields - system prompts for missing data]
- [Example: Invalid diagnosis codes - system validates against current ICD-10 standards]
- [Example: Duplicate claim submission - system detects and flags potential duplicates]

### Business Rule Exceptions

- [Example: Claim exceeds member benefit maximum - route to manual review queue]
- [Example: Service date is before member eligibility start date - deny with clear reason code]
- [Example: Out-of-network provider requires special handling - flag for benefit verification]

### System/Integration Failures

- [Example: Clearinghouse connection fails - queue claims for retry with automatic reprocessing]
- [Example: Eligibility system unavailable - allow manual eligibility verification as a fallback]
- [Example: Payment system timeout - maintain transaction integrity and prevent duplicate payments]

### Error Recovery & User Guidance

- [Example: User attempts to process claim for inactive member - provide clear error message and suggested actions]
- [Example: Session timeout during claim entry - auto-save draft and allow recovery]
- [Example: Bulk operation partially fails - provide detailed error report showing successes and failures]

## Epic-Level Acceptance Criteria

What must be true for this entire epic to be considered complete and successful? These are high-level criteria that span the entire capability, not detailed story-level acceptance criteria.

- [Example: All core claims processing workflows are functional end-to-end]
- [Example: System can process at least 10,000 claims per day]
- [Example: All HIPAA audit logging requirements are met]
- [Example: Users can complete standard workflows 40% faster than the current process]
- [Example: 95% of auto-adjudicated claims are processed without errors]

## Compliance & Regulatory Considerations

What compliance, regulatory, or security requirements must this capability meet?

- HIPAA requirements: [PHI handling, audit logging, access controls]
- State insurance regulations: [specific state requirements]
- Industry standards: [EDI/X12, NCPDP, etc.]
- Security requirements: [data encryption, authentication, etc.]

## Integration Points & Data Needs

### Key Integrations

What systems does this need to integrate with?

- [Example: Clearinghouse for claim submissions]
- [Example: EHR systems for medical documentation]
- [Example: Payment processing system]

### Data Requirements

What data sources are needed? What data must be captured or generated?

- [Example: Member eligibility and benefits data]
- [Example: Provider contract and fee schedule data]
- [Example: Historical claims data for pattern analysis]

## Assumptions & Constraints

### Key Assumptions

What are we assuming to be true?

- [Example: Clearinghouse API will be available by Q2]
- [Example: Current claims data quality is sufficient for migration]

### Known Constraints

What limitations or constraints must we work within?

- [Example: Must support legacy claim format during transition period]
- [Example: Limited to current infrastructure capabilities]
- [Example: Budget cap of $X for Phase 1]

## Risks & Mitigation Strategies

What are the major risks to successful delivery, and how will we address them?

| Risk | Impact | Mitigation Strategy |
|---|---|---|
| [Description of risk] | [High/Med/Low] | [How we'll address it] |

## Release Strategy

### Phasing Approach

How will we roll this out? What's the phased delivery plan?

**Phase 1 (MVP):** [Core capabilities for initial release]

**Phase 2:** [Enhanced features and improvements]

**Phase 3:** [Advanced capabilities and optimization]

### Rollout Plan

- Pilot users/groups: [Who tests first?]
- Training requirements: [What training is needed?]
- Communication plan: [How do we inform stakeholders?]
- Cutover strategy: [How do we transition from old to new?]

## User Stories Breakdown

High-level list of user stories that will comprise this epic. This will be refined and expanded as the epic is developed.

| User Story | Priority | Phase |
|---|---|---|
| As a [role], I want to [action], so that [benefit] | [High/Med/Low] | [1, 2, 3] |

## Open Questions & Decisions Needed

What questions need to be answered? What decisions need to be made before we can proceed?

| Question/Decision | Owner | Target Date |
|---|---|---|
| [What needs to be decided or answered?] | [Who owns this?] | [When do we need an answer?] |

## Stakeholder Approval

| Role | Name | Date Approved |
|---|---|---|
| Product Owner | | |
| Business Sponsor | | |
| Engineering Lead | | |
| Compliance (if applicable) | | |

## Change History

| Date | Updated By | Changes Made |
|---|---|---|
| [MM/DD/YYYY] | [Name] | [Description of changes] |

## Supporting Materials & References

- Market research or competitive analysis
- User research findings or interviews
- Technical architecture documents
- Design mockups or prototypes
- Business case or ROI analysis
