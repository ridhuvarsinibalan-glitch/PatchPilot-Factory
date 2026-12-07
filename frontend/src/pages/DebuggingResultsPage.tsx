import React from 'react';
import type { DebugCycleReport } from '../types/factory';
import { DebugDiffPanel } from '../components/debugging/DebugDiffPanel';

interface DebuggingResultsPageProps {
  reports: DebugCycleReport[];
}

export const DebuggingResultsPage: React.FC<DebuggingResultsPageProps> = ({ reports }) => {
  return <DebugDiffPanel reports={reports} />;
};
