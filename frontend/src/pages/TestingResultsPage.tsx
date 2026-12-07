import React from 'react';
import type { TestRunReport } from '../types/factory';
import { TestResultsPanel } from '../components/testing/TestResultsPanel';

interface TestingResultsPageProps {
  reports: TestRunReport[];
}

export const TestingResultsPage: React.FC<TestingResultsPageProps> = ({ reports }) => {
  return <TestResultsPanel reports={reports} />;
};
