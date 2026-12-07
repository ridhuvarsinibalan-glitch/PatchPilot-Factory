import React from 'react';
import type { ProjectDocumentation } from '../types/factory';
import { DocumentationViewer } from '../components/docs/DocumentationViewer';

interface DocumentationPageProps {
  documentation: ProjectDocumentation | null;
}

export const DocumentationPage: React.FC<DocumentationPageProps> = ({ documentation }) => {
  return <DocumentationViewer documentation={documentation} />;
};
