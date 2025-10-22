#!/usr/bin/python
import time
import re
from subprocess import Popen, PIPE
from math import ceil
from string import zfill
import logging

#global value for local slurm location.
slurm_path='/cm/shared/apps/slurm/current'

def _makeFloat(s):
    '''Helper function for wrapping types into floats.'''
    if isinstance(s,str):
        s = s.strip()
        if s.lower().startswith('inf'): return float('inf')
    if s.upper() == 'N/A': return 0
    return float(s) if s else 0

def memFormat(x, pos='',justify=None):
    '''Convert any int in KiB memory string into a nice looking string.'''
    ret=''
    for l in ['kiB','MiB','GiB','TiB','PiB','EiB','ZiB','YiB']:
        if x == 0:
            ret= str(round(x,0))+l
            if justify is not None: return ret.rjust(justify)
            return ret
        if x <= 1:
            ret= str(round(x,3))+l
            if justify is not None: return ret.rjust(justify)
            return ret
        if x <= 10:
            ret= str(round(x,2))+l
            if justify is not None: return ret.rjust(justify)
            return ret
        if x <= 100:
            ret= str(round(x,1))+l
            if justify is not None: return ret.rjust(justify)
            return ret
        if x <= 1000:
            ret= str(round(x,0))+l
            if justify is not None: return ret.rjust(justify)
            return ret
        x = float(x) / 1024
    ret= str(round(x*1024,0))+'YiB'
    if justify is not None: return ret.rjust(justify)
    return ret

def diskFormat(x, pos='',justify=None):
    '''Convert an int in KiB into a nice looking string for disk usage.'''
    return memFormat(x,pos,justify)

def humanTimeFormat(s, pos='',justify=None):
    '''Write a number in seconds in a way that makes humans able to understand it.'''
    ret=''
    if s == float('inf'): return 'Forever'
    if s <= 60:
        ret = str(round(s,3))+'s'
        if justify is not None: return ret.rjust(justify)
        return ret
    m = int(s) / 60
    s = s % 60
    if m <= 60:
        ret = str(m)+'m'+str(round(s,1))+'s'
        if justify is not None: return ret.rjust(justify)
        return ret
    h = m / 60
    m = m % 60
    if h <= 60:
        ret = str(h)+'h'+str(m)+'m'+str(int(s))+'s'
        if justify is not None: return ret.rjust(justify)
        return ret
    d = h / 24
    h = h % 24
    if d <= 365:
        ret = str(d)+'d'+str(h)+'h'+str(m)+'m'+str(int(s))+'s'
        if justify is not None: return ret.rjust(justify)
        return ret
    y = d / 365
    d = d % 365
    ret = str(y)+'y'+str(d)+'d'+str(h)+'h'+str(m)+'m'+str(int(s))+'s'
    if justify is not None: return ret.rjust(justify)
    return ret

def slurmTimeFormat(t,rounding=False):
    '''Convert a number in seconds into a format slurm interprets.'''
    t = _makeFloat(t)
    if t == float('inf'):
        return 'UNLIMITED'
    if t <= 0:
        return 0
    s = int(t%60)
    m = int(t/60)
    if m==0:
        return '00:'+zfill(s,2)
    h = int(m/60)
    m = m%60
    if h==0:
        if rounding:
            return zfill(m+1,2)+':00'
        else:
            return zfill(m,2)+':'+zfill(s,2)
    d = int(h/24)
    h = h%24
    if d==0:
        if rounding:
            return zfill(h+1,2)+':00:00'
        else:
            return zfill(h,2)+':'+zfill(m,2)+':'+zfill(s,2)
    else:
        if rounding:
            if h<12:
                return str(d)+'-12:00:00'
            else:
                return str(d+1)+'-00:00:00'
        else:
            return str(d)+'-'+zfill(h,2)+':'+zfill(m,2)+':'+zfill(s,2)

def dateParser(datestring):
    '''Convert a date string into epoch time, and return 0 if it's one of a few known fail strings.'''
    if not datestring:
        return float(0)
    if datestring.lower() == '':
        return float(0)
    if datestring.lower() == 'none':
        return float(0)
    if datestring.lower() == 'unknown':
        return float(0)
    d = time.strptime(datestring,'%Y-%m-%dT%H:%M:%S')
    return time.mktime(d)

def timeParser(timestring,partition_limit=3600):
    '''Convert a time string into a number in seconds, returning 0 in a few known fail states.'''
    if timestring.lower() == '':
        return float(0)
    if timestring.lower() == 'none':
        return float(0)
    if timestring.lower() == 'unknown':
        return float(0)
    if timestring.lower() == 'unlimited':
        return float('inf')
    if timestring.lower() == 'invalid':
        return float(0)
    if timestring == 'Partition_Limit':
        return float(partition_limit)
    if timestring == '':
        return float(0)
    t = timestring.split('-')
    d=0
    if len(t)>1:
        d = int(t[0])
        t = [t[1]]
    try:
        h,m,s = t[0].split(':')
    except:
        h=0
        m,s = t[0].split(':')
    return float(s)+int(m)*60+int(h)*3600+int(d)*86400

def memParser(memstring):
    '''Parse a slurm-origined string into an int in KiB.'''
    if memstring=='': return 0
    if memstring=='0': return 0
    if memstring.lower().startswith('n/a'): return 0
    mult=1
    if memstring[-1].lower()=='k':
        mult=mult*1
    if memstring[-1].lower()=='m':
        mult=mult*1024
    if memstring[-1].lower()=='g':
        mult=mult*1024*1024
    if memstring[-1].lower()=='t':
        mult=mult*1024*1024*1024
    return int(float(memstring[:-1])*mult)

def memPrinter(memstring):
    '''Nicely reformat a Slurm-origined memory string into something pretty.'''
    if memstring=='': return '0kiB'
    if memstring=='0': return '0kiB'
    mem = float(memParser(memstring))
    for u in ['kiB','MiB','GiB','TiB']:
        if mem/1024 < 0.1:
            return str(round(mem,3))+u
        else:
            mem = mem/1024
    return str(round(mem,3))+'YiB'

def reqMemParser(memstring,cpus,nodes):
    '''Parse the ReqMem field into an int in KiB.'''
    if memstring=='': return 0
    if memstring=='0': return 0
    mult=1
    if memstring[-1]=='n':
        mult=nodes
    if memstring[-1]=='c':
        mult=cpus
    return memParser(memstring[:-1])*mult

def tresParser(tresstring):
    '''Convert a TRES string into a readable dict.'''
    if tresstring =='': return {}
    parts = [x.strip().split('=') for x in tresstring.strip().split(',')]
    ret={}
    for part in parts:
        if part[0].lower() == 'mem':
            ret[part[0]]=memParser(part[1])
        else:
            ret[part[0]]=_makeFloat(part[1])
    return ret

def gresParser(gresstring):
    '''Convert a GRES string into a readable dict.'''
    if gresstring =='': return {}
    if gresstring.strip() =='(null)': return {}
    parts = [x.strip().split(':') for x in gresstring.strip().split(',')]
    ret={}
    for part in parts:
        ret[part[0]]=_makeFloat(part[1])
    return ret

def commaListParser(cstring,func=str):
    '''Split a comma-separated list into sections, then perform func on each part.'''
    if cstring =='': return []
    return [func(x) for x in cstring.split(',')]

def _escapeRangeSplitter(s,range='-',sep=',',sublist_start='[',sublist_end=']'):
    '''Split a range up into sections, but also parse sublist properly in the Slurm nodelist format.'''
    escaped=0
    parts=[]
    part=''
    for c in s:
        if c == sep:
            if escaped <= 0:
                parts.append(part)
                part=''
                continue
            else:
                part = part + c
                continue
        else:
            if c == sublist_start:
                escaped=escaped + 1
            if c == sublist_end:
                escaped=escaped - 1
            part = part + c
    parts.append(part)
    return parts

def _rangeGetter(toparse,prefix,ranger='-',sep=','):
    '''Convert a range into a list of actual nodes, given their prefix.'''
    output=[]
    for element in toparse.split(sep):
        r = element.split(ranger)
        length = len(r[0])
        r = [int(x) for x in r]
        if len(r)>1:
            r = range(r[0],r[1]+1)
        for n in r:
            output.append(prefix+str(n).zfill(length))
    return output

def nodeListParser(s):
    '''Fully parse a Slurm nodelist into a list of nodes.'''
    if s =='': return []
    if s.lower()=='(null)': return []
    if s.lower()=='none assigned': return []
    parts = _escapeRangeSplitter(s)
    extraparts=[]
    originalparts=parts[:]
    for n, part in enumerate(parts):
        if '[' in part:
            prefix = part[:part.index('[')]
            toparse = part[part.index('[')+1:part.index(']')]
            originalparts.remove(part)
            extraparts = extraparts + _rangeGetter(toparse, prefix)
    return originalparts+extraparts

def _numberChunker(numlist):
    '''Slurm produces chunked ranges of nodes. Convert these ranges into a list of list of node numbers.'''
    numlist.sort()
    out=[]
    for n in numlist:
        if len(out)==0: out.append([n])
        else:
            if int(n) == int(out[-1][-1])+1:
                out[-1].append(n)
            else:
                out.append([n])
    for n, r in enumerate(out):
        if len(r)>1:
            out[n]=[r[0],r[-1]]
    return out

def nodePrefixSplit(node):
    '''Split off the node name prefix from the node names.'''
    m = re.match(r'(\D+)(\d+)',node)
    if m:
        return m.group(1), m.group(2)
    else:
        return node, ''

def nodelistFormat(nodelist):
    '''Convert a list of nodes into a minimised Slurm-compatible format.'''
    nodelist.sort()
    names=[]
    nlist=[]
    for node in nodelist:
        prefix, num = nodePrefixSplit(node)
        if len(nlist)==0:
            nlist.append([prefix,[num]])
        else:
            if prefix==nlist[-1][0]:
                nlist[-1][1].append(num)
            else:
                nlist.append([prefix,[num]])

    for n, i in enumerate(nlist):
        st=''
        listed=_numberChunker(i[1])
        for m,r in enumerate(listed):
            if len(r)==1:
                listed[m]=r[0]
            else:
                listed[m]='-'.join(r)
        listed = ','.join(listed)
        if any(x in listed for x in [',','-']):
            nlist[n] = i[0]+'['+listed+']'
        else:
            nlist[n] = i[0]+listed
    return ','.join(nlist)

def nodelineParser(s):
    '''Specifically, the node information from scontrol jobs.'''
    if s =='': return {}
    parts = [x.strip().split('=') for x in s.strip().split(' ')]
    ret={}
    for node in nodeListParser(parts[0][0]):
        if node not in ret:
            ret[node]={}
        for part in parts[1:]:
            if part[0].lower() == 'cpu_ids':
                ret[node][part[0]]=_rangeGetter(part[1],'')
            if part[0].lower() == 'mem':
                ret[node][part[0]]=memParser(part[1]+'M')
    return ret


def getSinfo(fields=None,path=None):
    '''Get sinfo and parse it.'''
    if path is None:
        path = slurm_path+'/bin/sinfo'
    if fields is None:
        fields = ['nodelist','cpus','memory']
    s = Popen([path,'-a','--noconvert','-O','all'], stdout=PIPE)
    data = [x.strip().split('|') for x in s.communicate()[0].strip().split('\n')]
    for n,d in enumerate(data):
        data[n] = [x.strip() for x in d]
    rfields = data[0]
    ret=set()
    for line in data[1:]:
        entry=[]
        for n, rf in enumerate(rfields):
            for f in fields:
                if f.lower() == rf.lower():
                    entry.append((f,line[n]))
        ret.add(tuple(entry)) #Deduplicate.
    ret = [dict(x) for x in ret]

    #Patch to correct ununited values
    for n,item in enumerate(ret):
        for field in item:
            if field.lower() == 'memory':
                item[field]=item[field]+'M' #Use kb, not MB
        ret[n]=item
    return ret

def getNodeInfo():
    '''Get node info and parse it.'''
    data = getSinfo(['nodelist','cpus','memory'])
    ret={}
    for obj in data:
        value = obj.copy()
        del value['nodelist']
        for i in value:
            if i.lower() == 'cpus':
                value[i]=_makeFloat(value[i])
            if i.lower() == 'memory':
                value[i]=memParser(value[i])
        ret[obj['nodelist']]=value
    return ret

def parseSinfo(obj):
    '''Parses out the strings into useful types from sinfo.'''
    val = {}
    for i in obj:
        #Node specific
        if i.lower() == 'user': val[i]=str(obj[i]) #Possibly parse for brackets?
        if i.lower() == 'avail': val[i]=str(obj[i])
        if i.lower() == 'version': val[i]=str(obj[i]) # Possible VersionParser
        if i.lower() == 'state': val[i]=str(obj[i])
        if i.lower() == 'reason': val[i]=str(obj[i])
        if i.lower() == 'gres': val[i]=gresParser(obj[i]) #Might be more - usually '(null)'
        if i.lower() == 'allocnodes': val[i]=str(obj[i]) #'all' or maybe not
        if i.lower() == 'preempt_mode': val[i]=str(obj[i]) #Could be one of a list.
        if i.lower() == 'active_features': val[i]=str(obj[i]).split(',')
        if i.lower() == 'avail_features': val[i]=str(obj[i]).split(',')
        if i.lower() == 'timestamp': val[i]=dateParser(obj[i])
        if i.lower() == 'cpus': val[i]=_makeFloat(obj[i])
        if i.lower() == 'tmp_disk': val[i]=_makeFloat(obj[i])
        if i.lower() == 'memory': val[i]=memParser(obj[i])
        if i.lower() == 'cpu_load': val[i]=_makeFloat(obj[i])
        if i.lower() == 'free_mem': val[i]=memParser(obj[i]+'M')
        if i.lower() == 'sockets': val[i]=_makeFloat(obj[i])
        if i.lower() == 'cores': val[i]=_makeFloat(obj[i])
        if i.lower() == 'threads': val[i]=_makeFloat(obj[i])
        if i.lower() == 'hostnames': val[i]=str(obj[i]) #MUST be single.
        if i.lower() == 'node_addr': val[i]=nodeListParser(obj[i])
        if i.lower() == 's:c:t': val[i]=[_makeFloat(q) for q in obj[i].split(':')]

        #Partition specific
        if i.lower() == 'partition': val[i]=str(obj[i])
        if i.lower() == 'groups': val[i]=str(obj[i]).split(',')
        if i.lower() == 'job_size': val[i]=[_makeFloat(q) for q in obj[i].split('-')]
        if i.lower() == 'defaulttime': val[i]=timeParser(obj[i])
        if i.lower() == 'timelimit': val[i]=timeParser(obj[i])
        if i.lower() == 'oversubscribe':
            if obj[i].lower()[0]=='y': val[i]=True
            else: val[i]=False
        if i.lower() == 'root':
            if obj[i].lower()[0]=='y': val[i]=True
            else: val[i]=False
        if i.lower() == 'nodelist': val[i]=nodeListParser(obj[i])
        if i.lower() == 'prio_tier': val[i]=_makeFloat(obj[i])
        if i.lower() == 'prio_job_factor': val[i]=_makeFloat(obj[i])
        if i.lower() == 'weight': val[i]=_makeFloat(obj[i])
        if i.lower() == 'nodes': val[i]=_makeFloat(obj[i])
        if i.lower() == 'max_cpus_per_node': val[i]=_makeFloat(obj[i])
        if i.lower() == 'nodes(a/i)': val[i]=[_makeFloat(q) for q in obj[i].split('/')]
        if i.lower() == 'nodes(a/i/o/t)': val[i]=[_makeFloat(q) for q in obj[i].split('/')]
        if i.lower() == 'cpus(a/i/o/t)': val[i]=[_makeFloat(q) for q in obj[i].split('/')]
    return val

def getSinfoParsed(fields=None,path=None,style='node'):
    '''Go and do the processing for sinfo.'''
    if style == 'node':
        if fields is None:
            fields = ['USER','AVAIL','VERSION','STATE','REASON','GRES','ALLOCNODES','PREEMPT_MODE','ACTIVE_FEATURES','AVAIL_FEATURES','TIMESTAMP','CPUS','TMP_DISK','MEMORY','CPU_LOAD','FREE_MEM','SOCKETS','CORES','THREADS','NODE_ADDR','S:C:T','PARTITION']
        fields.append('hostnames')
    if style == 'partition':
        if fields is None:
            fields=['GROUPS','JOB_SIZE','DEFAULTTIME','TIMELIMIT','OVERSUBSCRIBE','ROOT','NODELIST','PRIO_TIER','PRIO_JOB_FACTOR','WEIGHT','NODES','MAX_CPUS_PER_NODE','NODES(A/I)','NODES(A/I/O/T)','CPUS(A/I/O/T)']
        fields.append('partition')
    data = getSinfo(fields,path)
    ret={}
    for obj in data:
        p = parseSinfo(obj)
        if style == 'node':
            if p['hostnames'] not in ret:
                ret[p['hostnames']] = p
            else:
                for i in ret[p['hostnames']]:
                    if i.lower()=='partition':
                        if isinstance(ret[p['hostnames']][i],str):
                            ret[p['hostnames']][i] = [ret[p['hostnames']][i]]
                        ret[p['hostnames']][i].append(p[i])
        else:
            ret[p['partition']] = p
    return ret

def getSacct(start=None,end=None,states=None,fields=None,jobs=None,accounts=None,nodes=None,path=None):
    '''Just get the sacct data as requested.'''
    lexec=[]
    if path is not None: lexec = [path]
    else: lexec = [slurm_path+'/bin/sacct']

    #Overrideable
    if states is None: states=['CD','F','CA','PR','TO','DL','OOM']
    lexec += ['-s',','.join(states)]
    if fields is None: fields = getSacctFields(path)
    lexec += ['-o',','.join(['jobid']+fields)]

    #Optional
    if start is not None: lexec += ['-S',start]
    if end is not None: lexec += ['-E',end]
    if jobs is not None: lexec += ['-j',','.join(jobs)]
    if nodes is not None: lexec += ['-N',','.join(nodes)]
    if accounts is not None: lexec += ['-A',','.join(accounts)]

    #Required parsing options
    lexec +=['-P','-a','-n','--noconvert']

    s = Popen(lexec,stdout=PIPE)
    data = [x.strip().split('|') for x in s.communicate()[0].strip().split('\n')]
    ret={}
    if data==[['']]: return {}
    for l in data:
        id=l[0]
        if '.' in id:
            fid,hid=id.split('.',1)
            if fid not in ret:
                ret[fid]={}
            if 'child' not in ret[fid]:
                ret[fid]['child']={}
            ret[fid]['child'][hid]={}
            for n,f in enumerate(fields):
                ret[fid]['child'][hid][f]=l[n+1]
        else:
            if id not in ret:
                ret[id]={}
            if 'child' not in ret[id]:
                ret[id]['child']={}
            if len(l)-1 == len(fields):
                for n,f in enumerate(fields):
                    ret[id][f]=l[n+1]
            else:
                raise ValueError (str(fields)+" cannot be pulled from "+str(l))
    return ret

def getSacctFields(path=None):
    '''Return the complete sacct fields from sacct itself.'''
    if path is None:
        path = slurm_path+'/bin/sacct'
    return sorted(Popen([path, '-e'], stdout=PIPE).communicate()[0].split())

def _parseSacct(jobdata):
    '''Take one sacct job data and do the parsing.'''
    for field in sorted(jobdata):
        if field.lower() == 'alloccpus': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'allocnodes': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'alloctres': jobdata[field]=tresParser(jobdata[field])
        elif field.lower() == 'reqtres': jobdata[field]=tresParser(jobdata[field])

        elif field.lower() == 'allocgres': jobdata[field]=gresParser(jobdata[field])
        elif field.lower() == 'reqgres': jobdata[field]=gresParser(jobdata[field])

        elif field.lower() == 'eligible': jobdata[field]=dateParser(jobdata[field])
        elif field.lower() == 'end': jobdata[field]=dateParser(jobdata[field])
        elif field.lower() == 'start': jobdata[field]=dateParser(jobdata[field])
        elif field.lower() == 'submit': jobdata[field]=dateParser(jobdata[field])

        elif field.lower() == 'mincpu': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'avecpu': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'cputimeraw': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'elapsed': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'groupid': jobdata[field]=_makeFloat(jobdata[field])

        elif field.lower() == 'avevmsize': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'averss': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'cputime': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'maxrss': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'maxvmsize': jobdata[field]=memParser(jobdata[field])

        elif field.lower() == 'ntasks': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'priority': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'consumedenergyraw': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'reqmem': 
            cpus=None
            nodes=None
            for ifield in jobdata:
                if ifield.lower() == 'reqcpus':
                    if not isinstance(jobdata[ifield], float):
                        jobdata[ifield]=_makeFloat(jobdata[ifield])
                    cpus=jobdata[ifield]
                if ifield.lower() == 'ncpus':
                    if not isinstance(jobdata[ifield], float):
                        jobdata[field]=_makeFloat(jobdata[ifield])
                    cpus=jobdata[ifield]
                if ifield.lower() == 'nodelist':
                    if not isinstance(jobdata[ifield], list):
                        jobdata[ifield]=nodeListParser(jobdata[ifield])
                    nodes=len(jobdata[ifield])
                if ifield.lower() == 'reqnodes':
                    if not isinstance(jobdata[ifield], float):
                        jobdata[ifield]=_makeFloat(jobdata[ifield])
                    nodes=jobdata[ifield]
                if ifield.lower() == 'nnodes':
                    if not isinstance(jobdata[ifield], float):
                        jobdata[ifield]=_makeFloat(jobdata[ifield])
                    nodes=jobdata[ifield]
            if cpus is not None and nodes is not None:
                jobdata[field]=reqMemParser(jobdata[field],cpus,nodes)
        elif field.lower() == 'reqcpus':
            if not isinstance(jobdata[field], float):
               jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'ncpus':
            if not isinstance(jobdata[field], float):
                jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'nodelist':
            if not isinstance(jobdata[field], list):
                jobdata[field]=nodeListParser(jobdata[field])
        elif field.lower() == 'reqnodes':
            if not isinstance(jobdata[field], float):
                jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'nnodes':
            if not isinstance(jobdata[field], float):
                jobdata[field]=_makeFloat(jobdata[field])

        elif field.lower() == 'timelimit': jobdata[field]=timeParser(jobdata[field])

        elif field.lower() == 'uid': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'gid': jobdata[field]=_makeFloat(jobdata[field])

        elif field.lower() == 'reserved': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'resvcpu': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'resvcpuraw': jobdata[field]=_makeFloat(jobdata[field])
        elif field.lower() == 'suspended': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'systemcpu': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'totalcpu': jobdata[field]=timeParser(jobdata[field])
        elif field.lower() == 'usercpu': jobdata[field]=timeParser(jobdata[field])

        elif field.lower() == 'avepages': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'maxpages': jobdata[field]=memParser(jobdata[field])

        elif field.lower() == 'avediskread': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'avediskwrite': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'maxdiskread': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'maxdiskwrite': jobdata[field]=memParser(jobdata[field])
        elif field.lower() == 'child': 
            iret={}
            for id in jobdata[field]:
                jobdata[field][id]=_parseSacct(jobdata[field][id])
    return jobdata

def parseSacct(jobdata):
    '''Take all the sacct job data and parse it.'''
    jobdata = jobdata.copy()
    for jobid in jobdata:
        jobdata[jobid]=_parseSacct(jobdata[jobid])
    return jobdata

def getSacctParsed(*args,**kwargs):
    '''Get sacct and parse it in one call'''
    return parseSacct(getSacct(*args,**kwargs))

def jobdataCollapseChildren(jobdata):
    '''Take the step data in each job and collapse it into a single large blob to handle a job cleaner.'''
    for jobid in jobdata:
        if 'child' in jobdata[jobid]:
            for cid in jobdata[jobid]['child']:
                cdata = jobdata[jobid]['child'][cid]
                for field in cdata:
                    if field not in jobdata[jobid]:
                        jobdata[jobid][field]=cdata[field]
                    else:
                        if field.lower() in ['eligible','start'] and cdata[field] < jobdata[jobid][field]:
                            jobdata[jobid][field]=cdata[field]
                        elif cdata[field] > jobdata[jobid][field]:
                            jobdata[jobid][field]=cdata[field]
            del jobdata[jobid]['child']

def jobdataOrderBy(jobdata,field):
    '''Sort the job data by the requested field.'''
    byfield={}
    for id in jobdata:
        for jfield in jobdata[id]:
            if jfield.lower() == field.lower():
                if jobdata[id][jfield] not in byfield:
                    byfield[jobdata[id][jfield]]={}
                byfield[jobdata[id][jfield]][id]=jobdata[id]
    return byfield

def jobdataOrderByThese(jobdata,*fields):
    '''Sort the job data by the requested fields.'''
    byfield={}
    for field in fields[::-1]:
        byfield=jobdataOrderBy(jobdata,field)
    if len(fields) > 1:
        for e in byfield:
            byfield[e]=jobdataOrderByThese(byfield[e],*fields[1:])
    return byfield

def _keywordParser(keywords,data):
    '''Tokenised parser for scontrol. Expects to see a dict of 'keyword':function to
translate the output into the correct type.'''
    output={}
    mode=''
    accumulator=''
    for word in [z.strip() for z in data.split()]:
        if '=' in word:
            matched=False
            for kw in keywords:
                if word.startswith(kw+'='):
                    matched=True
                    #We're into a different mode.
                    if mode not in output:
                       output[mode]=[]
                    output[mode].append(accumulator)
                    mode = kw
                    accumulator=word.split('=',1)[1]
            if not matched:
                accumulator += ' '+word
        else:
            accumulator += ' '+word
    if mode not in output:
        output[mode]=[]
    output[mode].append(accumulator)
    if '' in output:
        del output['']
    for val in output:
        for n,d in enumerate(output[val]):
            output[val][n]=keywords[val](d)
        if len(output[val])==1:
            output[val]=output[val][0]
    return output

def getScontrolJob(job,path=None):
    '''Get job data out of scontrol'''
    if path is None:
        path = slurm_path+'/bin/scontrol'
    return Popen([path, '-ad','show','job',job], stdout=PIPE).communicate()[0]

def getScontrolJobs(path=None):
    '''Get all job data out of scontrol.'''
    if path is None:
        path = slurm_path+'/bin/scontrol'
    return filter(bool,getScontrolJob('',path).split('\n\n'))

def getScontrolJobParsed(job,path=None):
    '''Get job data out of scontrol and parse it.'''
    data = getScontrolJob(job,path)
    return parseScontrolJob(data)

def getScontrolJobsParsed(path=None):
    '''Get all job data out of scontrol and parse it.'''
    data = getScontrolJobs(path)
    out={}
    for n,d in enumerate(data):
        data=parseScontrolJob(d)
        out[data['JobId']]=data
    return out

def parseScontrolJob(scontrol_output):
    '''Do the heavy lifting of parsing scontrol job data.'''
    scontrol_keywords={'Account':str,
    'AdminComment':str,
    'AllocNode:Sid':str,
    'ArrayJobId':str,
    'ArrayTaskId':str,
    'ArrayTaskThrottle':str,
    'BatchFlag':str,
    'BatchHost':str,
    'BurstBuffer':str,
    'Command':str,
    'Comment':str,
    'Conn-Type':str,
    'Contiguous':str,
    'CoreSpec':str,
    'CPUs/Task':int,
    'Deadline':str,
    'Dependency':str,
    'DerivedExitCode':str,
    'EligibleTime':dateParser,
    'EndTime':dateParser,
    'ExcNodeList':nodeListParser,
    'ExitCode':str,
    'Features':str,
    'Geometry':str,
    'Gres':gresParser,
    'GroupId':str,
    'JobId':str,
    'JobName':str,
    'JobState':str,
    'Licenses':str,
    'MCS_label':str,
    'MinCPUsNode':int,
    'MinMemoryCPU':memParser,
    'MinMemoryNode':memParser,
    'MinTmpDiskNode':memParser,
    'Network':str,
    'Nice':int,
    'NodeList':nodeListParser,
    'Nodes':nodelineParser,
    'NtasksPerN:B:S:C':str,
    'NumCPUs':float,
    'NumNodes':str,
    'NumTasks':int,
    'OverSubscribe':str,
    'Partition':str,
    'Power':str,
    'PreemptTime':timeParser,
    'PreSusTime':timeParser,
    'Priority':float,
    'QOS':str,
    'Reason':str,
    'Reboot':float,
    'ReqB:S:C:T':str,
    'ReqNodeList':str,
    'Requeue':bool,
    'ReservationName':str,
    'Reservation':str,
    'Restarts':str,
    'Rotate':str,
    'RunTime':timeParser,
    'SchedNodeList':nodeListParser,
    'SecsPreSuspend':str,
    'Shared':str,
    'Socks/Node':str,
    'StartTime':dateParser,
    'StdErr':str,
    'StdIn':str,
    'StdOut':str,
    'SubmitTime':dateParser,
    'SuspendTime':str,
    'Switches':str,
    'TimeLimit':timeParser,
    'TimeMin':str,
    'TRES':tresParser,
    'UserId':str,
    'WCKey':str,
    'WorkDir':str}

    output = _keywordParser(scontrol_keywords,scontrol_output)
    for val in output:
        if val.lower() == 'nodes': #Workaround to improve parsing
           if isinstance(output[val],list):
               nodes={}
               [nodes.update(x) for x in output[val]]
               output[val]=nodes
    return output

def getScontrolNode(node,path=None):
    '''Get scontrol node data.'''
    if path is None:
        path = slurm_path+'/bin/scontrol'
    if not node:
        return Popen([path, '-ad','show','nodes'], stdout=PIPE).communicate()[0]
    else:
        return Popen([path, '-ad','show','nodes',node], stdout=PIPE).communicate()[0]

def getScontrolNodes(path=None):
    '''Get scontrol nodes data.'''
    return getScontrolNode('',path)

def getScontrolNodeParsed(node,path=None):
    '''Get scontrol node data and parse it.'''
    return parseScontrolNode(getScontrolNode(node,path).strip())

def getScontrolNodesParsed(path=None):
    '''Get all scontrol nodes data and parse it.'''
    out = {}
    data = getScontrolNode('',path)
    data = filter(bool,[x.strip() for x in data.split('\n\n')])
    for l in data:
        node=parseScontrolNode(l)
        out[node['NodeHostName']]=node
    return out

def parseScontrolNode(scontrol_output):
    '''Do the heavy lifting of parsing scontrol node data.'''
    scontrol_keywords={'NodeName':str,
    'NodeAddr':str,
    'NodeHostName':str,
    'Version':str,
    'Owner':str,
    'MCS_label':str,
    'BootTime':dateParser,
    'SlurmdStartTime':dateParser,
    'State':str,
    'Reason':str,
    'OS':str,
    'Arch':str,
    'Boards':_makeFloat,
    'Sockets':_makeFloat,
    'CoresPerSocket':_makeFloat,
    'ThreadsPerCore':_makeFloat,
    'TmpDisk':lambda q: memParser(q+'M'),
    'AvailableFeatures':commaListParser,
    'ActiveFeatures':commaListParser,
    'Gres':gresParser,
    'GresDrain':str,
    'GresUsed':gresParser,
    'Weight':_makeFloat,
    'CPUAlloc':_makeFloat,
    'CPUErr':_makeFloat,
    'CPUTot':_makeFloat,
    'CPULoad':_makeFloat,
    'RealMemory':lambda q: memParser(q+'M'),
    'AllocMem':lambda q: memParser(q+'M'),
    'FreeMem':lambda q: memParser(q+'M'),
    'CapWatts':str,
    'CurrentWatts':str,
    'LowestJoules':str,
    'ConsumedJoules':str,
    'ExtSensorsJoules':str,
    'ExtSensorsWatts':str,
    'ExtSensorsTemp':str}

    output = _keywordParser(scontrol_keywords,scontrol_output)
    return output

def getScontrolReservation(reservation,path=None):
    '''Get one reservation out of scontrol.'''
    if path is None:
        path = slurm_path+'/bin/scontrol'
    if not reservation:
        return Popen([path, '-ado','show','reservations'], stdout=PIPE).communicate()[0].strip()
    else:
        return Popen([path, '-ado','show','reservation',reservation], stdout=PIPE).communicate()[0].strip()

def getScontrolReservations(path=None):
    '''Get all reservation out of scontrol.'''
    if path is None:
        path = slurm_path+'/bin/scontrol'
    data = getScontrolReservation('',path)
    return filter(bool,data.split('\n'))

def getScontrolReservationParsed(reservation,path=None):
    '''Get one parsed reservation out of scontrol.'''
    return parseScontrolReservation(getScontrolReservation(reservation,path).strip())

def getScontrolReservationsParsed(path=None):
    '''Get all parsed reservations out of scontrol.'''
    out = {}
    data = getScontrolReservations(path)
    for r in data:
        res=parseScontrolReservation(r)
        out[res['ReservationName']]=res
    return out

def parseScontrolReservation(scontrol_output):
    '''Do the heavy lifting of parsing scontrol reservations.'''
    scontrol_keywords={'ReservationName':str,
    'StartTime':dateParser,
    'EndTime':dateParser,
    'Duration':timeParser,
    'Nodes':nodeListParser,
    'NodeCnt':_makeFloat,
    'CoreCnt':_makeFloat,
    'Features':commaListParser,
    'PartitionName':str,
    'Flags':commaListParser,
    'TRES':tresParser,
    'Users':commaListParser,
    'Accounts':commaListParser,
    'Licenses':str,
    'State':str,
    'BurstBuffer':str,
    'Watts':_makeFloat}

    output = _keywordParser(scontrol_keywords,scontrol_output)
    return output
